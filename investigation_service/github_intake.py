"""Signed GitHub App event inbox; static intake only, never execution."""
from dataclasses import dataclass
import hashlib
import hmac
import json
import os
import re
import time
from .auth import OWNER
from .store import Store, NotFound, Conflict

NAME=re.compile(r"[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}")
SHA=re.compile(r"[a-f0-9]{40}")
DELIVERY=re.compile(r"[A-Za-z0-9_-]{1,128}")
MAX_INBOX=5000

@dataclass(frozen=True)
class Grant:
    installation_id: int
    repository_id: int
    repository: str
    owner: str
    def __post_init__(self):
        if (type(self.installation_id) is not int or self.installation_id<=0 or
            type(self.repository_id) is not int or self.repository_id<=0 or
            not NAME.fullmatch(self.repository) or not OWNER.fullmatch(self.owner)):
            raise ValueError("Invalid operator grant")

def configured_grants():
    grants=[Grant(**item) for item in json.loads(os.environ.get("PROJECTX_GITHUB_GRANTS","[]"))]
    if len(grants)!=len({(g.installation_id,g.repository_id) for g in grants}):
        raise ValueError("Duplicate repository grants")
    return grants

class Inbox:
    def __init__(self,store:Store,grants:list[Grant],secret:bytes|None):
        if secret is not None and len(secret)<32: raise ValueError("Webhook secret too short")
        self.store=store; self.grants={(g.installation_id,g.repository_id):g for g in grants};self.secret=secret
        with store.connect() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS github_inbox(
              delivery TEXT PRIMARY KEY, body_sha256 TEXT UNIQUE NOT NULL, owner TEXT NOT NULL,
              installation_id INTEGER NOT NULL, repository_id INTEGER NOT NULL, repository TEXT NOT NULL,
              kind TEXT NOT NULL, number INTEGER NOT NULL, action TEXT NOT NULL,
              title TEXT NOT NULL, base_sha TEXT, head_sha TEXT, received_at REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS inbox_owner ON github_inbox(owner,received_at);
            """)

    def accept(self,body:bytes,signature:str,delivery:str,event:str):
        if not self.secret or not hmac.compare_digest("sha256="+hmac.digest(self.secret,body,"sha256").hex(),signature):
            raise PermissionError("Invalid webhook signature")
        if not DELIVERY.fullmatch(delivery): raise ValueError("Invalid delivery identity")
        if event not in ("issues","pull_request"): return None,False
        try:
            payload=json.loads(body)
            action=payload["action"]
            if action not in ("opened","reopened","synchronize"): return None,False
            installation,repo=payload["installation"]["id"],payload["repository"]
            grant=self.grants.get((installation,repo["id"]))
            if grant is None or repo["full_name"].lower()!=grant.repository.lower():
                raise PermissionError("Repository installation not approved")
            item=payload["issue" if event=="issues" else "pull_request"]
            number=item["number"]
            title=item["title"]
            if type(number) is not int or number<=0 or not isinstance(title,str):raise ValueError()
            base=head=None
            if event=="pull_request":
                # Do not give a base installation token access to arbitrary forks.
                if item["base"]["repo"]["id"]!=grant.repository_id or item["head"]["repo"]["id"]!=grant.repository_id:
                    raise ValueError("Fork PR source acquisition not supported")
                base,head=item["base"]["sha"],item["head"]["sha"]
                if not SHA.fullmatch(base) or not SHA.fullmatch(head): raise ValueError()
        except (KeyError,TypeError,AttributeError,ValueError) as exc:
            raise ValueError("Unsupported or malformed event payload") from exc
        digest=hashlib.sha256(body).hexdigest()
        with self.store.transaction() as db:
            existing=db.execute("SELECT * FROM github_inbox WHERE delivery=? OR body_sha256=?",(delivery,digest)).fetchone()
            if existing:
                if existing["body_sha256"]!=digest or existing["owner"]!=grant.owner:raise Conflict("Delivery identity conflict")
                return self.view(existing),False
            if db.execute("SELECT COUNT(*) FROM github_inbox").fetchone()[0]>=MAX_INBOX:raise Conflict("Inbox capacity reached")
            db.execute("INSERT INTO github_inbox VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       (delivery,digest,grant.owner,installation,grant.repository_id,grant.repository,event,number,action,title[:200],base,head,time.time()))
            return self.view(db.execute("SELECT * FROM github_inbox WHERE delivery=?",(delivery,)).fetchone()),True

    @staticmethod
    def view(row):
        return {key:row[key] for key in ("delivery","repository","kind","number","action","title","base_sha","head_sha","received_at")}

    def list(self,owner):
        with self.store.connect() as db:
            return [self.view(row) for row in db.execute("SELECT * FROM github_inbox WHERE owner=? ORDER BY received_at DESC LIMIT 50",(owner,))]

    def granted_pr(self,delivery):
        """Operator-only static acquisition: check the current grant, not only old event."""
        with self.store.connect() as db:
            row=db.execute("SELECT * FROM github_inbox WHERE delivery=? AND kind='pull_request'",(delivery,)).fetchone()
            if row is None:raise NotFound()
            grant=self.grants.get((row["installation_id"],row["repository_id"]))
            if grant is None or grant.owner!=row["owner"] or grant.repository!=row["repository"]:raise PermissionError("Grant revoked or changed")
            return grant, dict(row)
