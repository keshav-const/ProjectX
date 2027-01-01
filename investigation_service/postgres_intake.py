"""PostgreSQL persistence for the existing verified GitHub event parser."""
from contextlib import contextmanager
from uuid import UUID

from database.migrate import connect_database
from .github_intake import Inbox, MAX_INBOX
from .store import Conflict, NotFound

# Serialize the global capacity decision and revocations in short transactions.
INBOX_LOCK = 70849001
FIELDS = """delivery_id AS delivery, body_sha256, owner_id::text AS owner,
 installation_id, repository_id, repository_name AS repository, kind,
 item_number AS number, action, title, base_sha, head_sha,
 extract(epoch from received_at)::float8 AS received_at"""


@contextmanager
def transaction(dsn):
    from psycopg.rows import dict_row
    with connect_database(dsn) as db:
        db.row_factory = dict_row
        db.execute("SET LOCAL statement_timeout = '5s'")
        db.execute("SET LOCAL search_path = pg_catalog")
        yield db


def canonical_owner(owner):
    try:
        return isinstance(owner, str) and str(UUID(owner)) == owner
    except ValueError:
        return False


class PostgresInbox(Inbox):
    def __init__(self, dsn, grants, secret):
        if secret is not None and len(secret) < 32:
            raise ValueError("Webhook secret too short")
        self.dsn, self.secret = dsn, secret
        self.grants = {(g.installation_id, g.repository_id): g for g in grants}
        if len(self.grants) != len(grants) or any(not canonical_owner(g.owner) for g in grants):
            raise ValueError("Invalid PostgreSQL grant")

    def _revoked(self, db, installation, repository):
        grant = self.grants[(installation, repository)]
        return db.execute("""
            SELECT 1 FROM projectx.installation_grants g
            JOIN projectx.repositories r ON r.github_repository_id=g.repository_id
            WHERE g.installation_id=%s AND g.repository_id=%s AND g.owner_id=%s
              AND r.full_name=%s
              AND NOT EXISTS (SELECT FROM projectx.github_installation_revocations i
                              WHERE i.installation_id=g.installation_id)
              AND NOT EXISTS (SELECT FROM projectx.github_repository_revocations p
                              WHERE (p.installation_id,p.repository_id)=(g.installation_id,g.repository_id))
        """, (installation, repository, grant.owner, grant.repository)).fetchone() is None

    def _save_revocations(self, installation, targets, action):
        with transaction(self.dsn) as db:
            db.execute("SELECT pg_advisory_xact_lock(%s)", (INBOX_LOCK,))
            changed = 0
            for repo in targets:
                if repo:
                    changed += db.execute("""
                        INSERT INTO projectx.github_repository_revocations
                        (installation_id,repository_id,reason) VALUES (%s,%s,%s)
                        ON CONFLICT DO NOTHING""", (installation,repo,action)).rowcount
                else:
                    changed += db.execute("""
                        INSERT INTO projectx.github_installation_revocations
                        (installation_id,reason) VALUES (%s,%s)
                        ON CONFLICT DO NOTHING""", (installation,action)).rowcount
            return {"revoked": True}, bool(changed)

    def _persist(self, grant, delivery, digest, event, number, action, title, base, head):
        with transaction(self.dsn) as db:
            db.execute("SELECT pg_advisory_xact_lock(%s)", (INBOX_LOCK,))
            if self._revoked(db, grant.installation_id, grant.repository_id):
                raise PermissionError("Missing or revoked grant")
            rows = db.execute(f"""SELECT {FIELDS} FROM projectx.webhook_deliveries
                WHERE delivery_id=%s OR body_sha256=%s""", (delivery,digest)).fetchall()
            if rows:
                row = rows[0]
                if (len(rows) != 1 or row["body_sha256"] != digest or
                        self._active(db, row) != grant or row["kind"] != event):
                    raise Conflict("Delivery identity conflict")
                return self.view(row), False
            if db.execute("SELECT count(*) AS n FROM projectx.webhook_deliveries").fetchone()["n"] >= MAX_INBOX:
                raise Conflict("Inbox capacity reached")
            row = db.execute(f"""
                INSERT INTO projectx.webhook_deliveries
                (delivery_id,body_sha256,owner_id,installation_id,repository_id,repository_name,
                 kind,item_number,action,title,base_sha,head_sha)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING {FIELDS}
            """, (delivery,digest,grant.owner,grant.installation_id,grant.repository_id,
                  grant.repository,event,number,action,title,base,head)).fetchone()
            return self.view(row), True

    def list(self, owner):
        if not canonical_owner(owner):
            return []
        grants = [g for g in self.grants.values() if g.owner == owner]
        if not grants:
            return []
        with transaction(self.dsn) as db:
            rows = db.execute(f"""SELECT {FIELDS} FROM projectx.webhook_deliveries d
                WHERE d.owner_id=%s AND EXISTS (
                    SELECT FROM unnest(%s::bigint[],%s::bigint[],%s::text[]) AS cfg(i,r,n)
                    JOIN projectx.installation_grants g ON (g.installation_id,g.repository_id)=(cfg.i,cfg.r)
                    JOIN projectx.repositories repo ON repo.github_repository_id=cfg.r
                    WHERE (cfg.i,cfg.r,cfg.n)=(d.installation_id,d.repository_id,d.repository_name)
                      AND g.owner_id=d.owner_id AND repo.full_name=cfg.n)
                AND NOT EXISTS (SELECT FROM projectx.github_installation_revocations i
                                WHERE i.installation_id=d.installation_id)
                AND NOT EXISTS (SELECT FROM projectx.github_repository_revocations p
                                WHERE (p.installation_id,p.repository_id)=(d.installation_id,d.repository_id))
                ORDER BY received_at DESC,delivery_id LIMIT 50""",
                (owner,[g.installation_id for g in grants],[g.repository_id for g in grants],
                 [g.repository for g in grants])).fetchall()
            return [self.view(row) for row in rows]

    def granted_pr(self, delivery):
        with transaction(self.dsn) as db:
            row = db.execute(f"""SELECT {FIELDS} FROM projectx.webhook_deliveries
                WHERE delivery_id=%s AND kind='pull_request'""", (delivery,)).fetchone()
            if row is None:
                raise NotFound()
            grant = self._active(db, row)
            if not grant:
                raise PermissionError("Grant revoked or changed")
            return grant, row
