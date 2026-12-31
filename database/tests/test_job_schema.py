from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import tempfile
import threading
import unittest
from uuid import uuid4

from database.migrate import MIGRATIONS, apply_migrations, connect_database, load_migrations


@unittest.skipUnless(os.environ.get("PROJECTX_TEST_DATABASE_URL"), "requires disposable real PostgreSQL")
class JobSchemaTests(unittest.TestCase):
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
            for prior in sorted(MIGRATIONS.glob("*.sql"))[:2]:
                (directory / prior.name).write_bytes(prior.read_bytes())
            self.assertEqual(apply_migrations(self.dsn, directory), [1, 2])
        with connect_database(self.dsn) as conn:
            self.owner = conn.execute("INSERT INTO projectx.users(github_id) VALUES (123) RETURNING id").fetchone()[0]
            self.other = conn.execute("INSERT INTO projectx.users(github_id) VALUES (456) RETURNING id").fetchone()[0]
            conn.execute("INSERT INTO projectx.artifacts(digest,byte_count) VALUES (%s,100)", ("a"*64,))
        self.assertEqual(apply_migrations(self.dsn), [m.version for m in load_migrations()][2:])

    def create_job(self, conn, key="fixture-0001", owner=None):
        return conn.execute("""
            INSERT INTO projectx.jobs(owner_id,idempotency_key,request,request_hash,fixture)
            VALUES (%s,%s,'{"fixture":"payment-python","repeats":2,"timeout_seconds":15}'::jsonb,
                %s,'payment-python') RETURNING id
        """, (owner or self.owner, key, "b"*64)).fetchone()[0]

    def claim(self, conn, job, attempt, token):
        # Demonstrates the required transaction ordering; this is not the
        # production adapter or an actual execution worker.
        conn.execute("""
            INSERT INTO projectx.job_attempts(job_id,attempt_number,claim_token,status)
            VALUES (%s,%s,%s,'running')
        """, (job, attempt, token))
        conn.execute("""
            UPDATE projectx.jobs SET status='running',attempt=%s,claim_token=%s,
            lease_until=now()+interval '30 seconds' WHERE id=%s
        """, (attempt, token, job))
        conn.execute("""
            INSERT INTO projectx.job_events(job_id,status,kind,attempt)
            VALUES (%s,'running','claimed',%s)
        """, (job, attempt))

    def test_constraints_on_idempotency_claim_state_and_evidence(self):
        from psycopg.errors import CheckViolation, ForeignKeyViolation, UniqueViolation
        with connect_database(self.dsn) as conn:
            job = self.create_job(conn)
            other_job = self.create_job(conn, owner=self.other)
            with self.assertRaises(UniqueViolation):
                with conn.transaction():
                    self.create_job(conn)
            for query in [
                "UPDATE projectx.jobs SET status='running',attempt=1 WHERE id=%s",
                "UPDATE projectx.jobs SET status='completed',attempt=1 WHERE id=%s",
                "UPDATE projectx.jobs SET status='failed',attempt=1 WHERE id=%s",
                "UPDATE projectx.jobs SET fixture='payment-typescript' WHERE id=%s",
                "UPDATE projectx.jobs SET attempt=3 WHERE id=%s",
                "UPDATE projectx.jobs SET status='cancelled' WHERE id=%s",
            ]:
                with self.subTest(query=query), self.assertRaises(CheckViolation):
                    with conn.transaction():
                        conn.execute(query, (job,))
            token = uuid4()
            self.claim(conn, job, 1, token)
            with self.assertRaises(ForeignKeyViolation):
                with conn.transaction():
                    conn.execute("""
                        UPDATE projectx.jobs SET status='running',attempt=1,claim_token=%s,
                          lease_until=now()+interval '30 seconds' WHERE id=%s
                    """, (token, other_job))
            with self.assertRaises(UniqueViolation):
                with conn.transaction():
                    conn.execute("""
                        INSERT INTO projectx.job_attempts(job_id,attempt_number,claim_token,status)
                        VALUES (%s,2,%s,'running')
                    """, (job, uuid4()))
            with self.assertRaises(ForeignKeyViolation):
                with conn.transaction():
                    conn.execute("""
                        UPDATE projectx.jobs SET status='completed',claim_token=NULL,lease_until=NULL,
                            verdict='inconclusive',artifact_digest=%s WHERE id=%s
                    """, ("c"*64, job))
            conn.execute("UPDATE projectx.job_attempts SET status='completed',finished_at=now() WHERE job_id=%s AND attempt_number=1", (job,))
            conn.execute("""
                UPDATE projectx.jobs SET status='completed',claim_token=NULL,lease_until=NULL,
                    verdict='inconclusive',artifact_digest=%s WHERE id=%s
            """, ("a"*64, job))
            conn.execute("INSERT INTO projectx.job_events(job_id,status,kind,attempt) VALUES (%s,'completed','completed',1)", (job,))
            self.assertEqual(conn.execute("""
                SELECT kind FROM projectx.job_events WHERE job_id=%s ORDER BY sequence
            """, (job,)).fetchall(), [("claimed",), ("completed",)])
            with self.assertRaises(ForeignKeyViolation):
                with conn.transaction():
                    conn.execute("DELETE FROM projectx.artifacts WHERE digest=%s", ("a"*64,))

    def test_independent_connections_skip_locked_claims(self):
        with connect_database(self.dsn) as conn:
            first = self.create_job(conn, "fixture-0001")
            second = self.create_job(conn, "fixture-0002")
            conn.execute("UPDATE projectx.jobs SET created_at=now()-interval '1 second' WHERE id=%s", (first,))
        ready = threading.Event()
        release = threading.Event()

        def first_worker():
            with connect_database(self.dsn) as conn:
                row = conn.execute("""
                    SELECT id FROM projectx.jobs WHERE status='queued'
                    ORDER BY created_at,id LIMIT 1 FOR UPDATE SKIP LOCKED
                """).fetchone()
                ready.set()
                if not release.wait(10):
                    raise RuntimeError("Competing worker did not finish")
                self.claim(conn, row[0], 1, uuid4())
                return row[0]

        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(first_worker)
            try:
                self.assertTrue(ready.wait(10))
                with connect_database(self.dsn) as conn:
                    row = conn.execute("""
                        SELECT id FROM projectx.jobs WHERE status='queued'
                        ORDER BY created_at,id LIMIT 1 FOR UPDATE SKIP LOCKED
                    """).fetchone()
                    self.assertEqual(row[0], second)
                    self.claim(conn, row[0], 1, uuid4())
            finally:
                release.set()
            self.assertEqual(pending.result(timeout=10), first)
        with connect_database(self.dsn) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM projectx.jobs WHERE status='running'").fetchone()[0], 2)
            self.assertEqual(conn.execute("SELECT count(DISTINCT claim_token) FROM projectx.job_attempts").fetchone()[0], 2)
            self.assertIsNone(conn.execute("SELECT id FROM projectx.jobs WHERE status='queued' FOR UPDATE SKIP LOCKED").fetchone())


if __name__ == "__main__":
    unittest.main()
