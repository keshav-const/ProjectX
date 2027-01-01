"""Operator-only static index acquisition and verified owner-scoped retrieval."""
import argparse
import json
import os
from pathlib import Path
import time
import httpx
from .artifacts import Artifacts
from .config import bind_storage, configured_root
from .github_intake import Inbox,configured_grants
from .github_source import GitHubSource,read_private_key
from .repo_index import build_index,search_index
from .store import Store,NotFound

class IndexStore:
    def __init__(self,inbox:Inbox,artifacts:Artifacts):
        self.inbox=inbox;self.artifacts=artifacts
        with inbox.store.connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS repo_indexes(
                       delivery TEXT NOT NULL REFERENCES github_inbox(delivery),
                       role TEXT NOT NULL CHECK(role IN ('base','head')), owner TEXT NOT NULL,
                       commit_sha TEXT NOT NULL, digest TEXT NOT NULL, indexed_at REAL NOT NULL,
                       PRIMARY KEY(delivery,role))""")

    def publish(self,delivery,role,index):
        if role not in ("base","head"): raise ValueError("Invalid PR revision role")
        grant,event=self.inbox.granted_pr(delivery)
        if index["repository"]!=grant.repository or index["commit"]!=event[role+"_sha"]:
            raise ValueError("Index does not match the granted PR revision")
        digest=self.artifacts.put(index)
        with self.inbox.store.transaction() as db:
            db.execute("""INSERT INTO repo_indexes VALUES(?,?,?,?,?,?)
                ON CONFLICT(delivery,role) DO UPDATE SET digest=excluded.digest,indexed_at=excluded.indexed_at
                WHERE repo_indexes.owner=excluded.owner AND repo_indexes.commit_sha=excluded.commit_sha""",
                       (delivery,role,grant.owner,index["commit"],digest,time.time()))
        return digest

    def context(self,owner,delivery,role,query):
        try: grant,_=self.inbox.granted_pr(delivery)
        except (NotFound,PermissionError):raise NotFound() from None
        if grant.owner!=owner:raise NotFound()
        with self.inbox.store.connect() as db:
            row=db.execute("SELECT * FROM repo_indexes WHERE owner=? AND delivery=? AND role=?",(owner,delivery,role)).fetchone()
        if row is None:raise NotFound()
        return read_context(self.artifacts,row,grant.repository,role,query)


def read_context(artifacts,row,repository,role,query):
    index=json.loads(artifacts.read(row["digest"]))
    if index["commit"]!=row["commit_sha"] or index["repository"]!=repository:raise ValueError("Index provenance mismatch")
    return {"repository":index["repository"],"commit":index["commit"],"role":role,"index_sha256":row["digest"],
            "indexed_files":len(index["files"]),"skipped_supported_files":index["skipped_supported_files"],
            "files_with_parse_errors":sum(bool(x["parse_errors"]) for x in index["files"]),
            "truncated_files":sum(bool(x["truncated"]) for x in index["files"]),
            "limitations":index["limitations"],"matches":search_index(index,query)}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--delivery",required=True)
    parser.add_argument("--role",choices=("base","head"),default="head")
    args=parser.parse_args()
    root=configured_root()
    backend=os.getenv("PROJECTX_PERSISTENCE","legacy")
    bind_storage(root,backend=="postgres")
    if backend=="postgres":
        from .postgres_intake import PostgresInbox, PostgresIndexes
        inbox=PostgresInbox(os.environ["PROJECTX_INDEX_DATABASE_URL"],configured_grants(),None)
        indexes=PostgresIndexes(inbox,Artifacts(root))
    elif backend=="legacy":
        inbox=Inbox(Store(root/"jobs.db"),configured_grants(),None)
        indexes=IndexStore(inbox,Artifacts(root))
    else:
        raise ValueError("Unknown index persistence backend")
    grant,event=inbox.granted_pr(args.delivery)
    key_path=Path(os.environ["PROJECTX_GITHUB_APP_PRIVATE_KEY"])
    key=read_private_key(key_path)
    with httpx.Client(timeout=10,follow_redirects=False,trust_env=False) as client:
        snapshot=GitHubSource(client,os.environ["PROJECTX_GITHUB_APP_ID"],key).acquire(grant,event[args.role+"_sha"])
    index=build_index(snapshot)
    digest=indexes.publish(args.delivery,args.role,index)
    print(json.dumps({"indexed_files":len(index["files"]),"commit":index["commit"],"index_sha256":digest}))

if __name__=="__main__":main()
