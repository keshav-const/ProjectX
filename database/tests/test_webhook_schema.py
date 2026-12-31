import os
from pathlib import Path
import tempfile
import unittest

from database.migrate import MIGRATIONS, apply_migrations, connect_database, load_migrations


@unittest.skipUnless(os.environ.get("PROJECTX_TEST_DATABASE_URL"), "requires disposable real PostgreSQL")
class WebhookSchemaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from psycopg.conninfo import conninfo_to_dict
        cls.dsn = os.environ["PROJECTX_TEST_DATABASE_URL"]
        options = conninfo_to_dict(cls.dsn)
        if (options.get("host") not in ("127.0.0.1", "::1") or
                options.get("dbname") != "projectx_test"):
            raise RuntimeError("Tests require a disposable loopback projectx_test database")

    def setUp(self):
        with connect_database(self.dsn) as conn:
            conn.execute("DROP SCHEMA IF EXISTS projectx CASCADE")
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            first = sorted(MIGRATIONS.glob("*.sql"))[0]
            (directory / first.name).write_bytes(first.read_bytes())
            self.assertEqual(apply_migrations(self.dsn, directory), [1])
        with connect_database(self.dsn) as conn:
            self.owner = conn.execute("INSERT INTO projectx.users(github_id) VALUES (123) RETURNING id").fetchone()[0]
            self.other = conn.execute("INSERT INTO projectx.users(github_id) VALUES (456) RETURNING id").fetchone()[0]
            conn.execute("INSERT INTO projectx.repositories(github_repository_id,full_name) VALUES (10, 'test/repo')")
            conn.execute("INSERT INTO projectx.installation_grants(installation_id,repository_id,owner_id) VALUES (20,10,%s)", (self.owner,))
        self.assertEqual(apply_migrations(self.dsn), [m.version for m in load_migrations()][1:])
        # A real upgrade must retain the original identity/grant.
        with connect_database(self.dsn) as conn:
            self.assertEqual(conn.execute(
                "SELECT owner_id FROM projectx.installation_grants WHERE installation_id=20 AND repository_id=10"
            ).fetchone()[0], self.owner)

    def insert(self, conn, *, delivery="delivery-1", digest="a"*64, owner=None,
               kind="pull_request", action="opened", base="b"*40, head="c"*40):
        conn.execute("""
            INSERT INTO projectx.webhook_deliveries(
                delivery_id,body_sha256,installation_id,repository_id,owner_id,
                repository_name,kind,item_number,action,title,base_sha,head_sha)
            VALUES (%s,%s,20,10,%s,'test/repo',%s,1,%s,'Synthetic event',%s,%s)
        """, (delivery, digest, owner or self.owner, kind, action, base, head))

    def test_deduplication_and_exact_granted_owner(self):
        from psycopg.errors import CheckViolation, ForeignKeyViolation, UniqueViolation
        with connect_database(self.dsn) as conn:
            self.insert(conn)
            for error, overrides in [
                (UniqueViolation, {"digest": "d"*64}),
                (UniqueViolation, {"delivery": "delivery-2"}),
                (ForeignKeyViolation, {"delivery": "delivery-3", "digest": "e"*64, "owner": self.other}),
                (CheckViolation, {"delivery": "delivery-4", "digest": "e"*64, "base": None}),
                (CheckViolation, {"delivery": "delivery-5", "digest": "e"*64, "kind": "issues"}),
                (CheckViolation, {"delivery": "delivery-6", "digest": "e"*64, "action": "closed"}),
            ]:
                with self.subTest(overrides=overrides), self.assertRaises(error):
                    with conn.transaction():
                        self.insert(conn, **overrides)
            self.insert(conn, delivery="delivery-issue", digest="d"*64, kind="issues", base=None, head=None)
            self.assertEqual(conn.execute("SELECT count(*) FROM projectx.webhook_deliveries").fetchone()[0], 2)

    def test_index_references_exact_owner_pins_and_existing_artifact(self):
        from psycopg.errors import ForeignKeyViolation, CheckViolation
        with connect_database(self.dsn) as conn:
            self.insert(conn)
            self.insert(conn, delivery="delivery-issue", digest="d"*64, kind="issues", base=None, head=None)
            conn.execute("INSERT INTO projectx.artifacts(digest,byte_count) VALUES (%s,200)", ("e"*64,))
            def index(delivery, owner, base, head, digest, role="head"):
                return conn.execute("""
                    INSERT INTO projectx.repo_indexes(delivery_id,owner_id,revision_role,base_sha,head_sha,artifact_digest)
                    VALUES (%s,%s,%s,%s,%s,%s) RETURNING commit_sha
                """, (delivery, owner, role, base, head, digest)).fetchone()[0]
            self.assertEqual(index("delivery-1",self.owner,"b"*40,"c"*40,"e"*64,role="base"),"b"*40)
            for error, args in [
                (ForeignKeyViolation, ("delivery-1",self.other,"b"*40,"c"*40,"e"*64)),
                (ForeignKeyViolation, ("delivery-1",self.owner,"b"*40,"f"*40,"e"*64)),
                (ForeignKeyViolation, ("delivery-1",self.owner,"b"*40,"c"*40,"f"*64)),
                (ForeignKeyViolation, ("delivery-issue",self.owner,"b"*40,"c"*40,"e"*64)),
                (CheckViolation, ("delivery-1",self.owner,"b"*40,"c"*40,"e"*64,"unknown")),
            ]:
                with self.subTest(args=args), self.assertRaises(error):
                    with conn.transaction():
                        index(*args)
            self.assertEqual(index("delivery-1",self.owner,"b"*40,"c"*40,"e"*64),"c"*40)
            with self.assertRaises(ForeignKeyViolation):
                with conn.transaction():
                    conn.execute("DELETE FROM projectx.artifacts WHERE digest=%s", ("e"*64,))

    def test_revocation_tombstones_survive_grant_removal(self):
        with connect_database(self.dsn) as conn:
            conn.execute("INSERT INTO projectx.github_installation_revocations(installation_id,reason) VALUES (20,'suspend')")
            conn.execute("INSERT INTO projectx.github_repository_revocations(installation_id,repository_id,reason) VALUES (20,10,'removed')")
            conn.execute("DELETE FROM projectx.installation_grants WHERE installation_id=20 AND repository_id=10")
            self.assertEqual(conn.execute("SELECT count(*) FROM projectx.github_installation_revocations").fetchone()[0],1)
            self.assertEqual(conn.execute("SELECT count(*) FROM projectx.github_repository_revocations").fetchone()[0],1)


if __name__ == "__main__":
    unittest.main()
