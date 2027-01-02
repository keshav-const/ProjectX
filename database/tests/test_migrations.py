from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import tempfile
import unittest

from database.migrate import (
    MIGRATIONS, MigrationError, apply_migrations, connect_database,
    load_migrations, pending_migrations, validate_connection_options,
)


class MigrationHistoryTests(unittest.TestCase):
    def test_repository_migrations_have_contiguous_history_and_checksums(self):
        migrations = load_migrations()
        self.assertEqual([m.version for m in migrations], list(range(1, len(migrations) + 1)))
        self.assertTrue(all(len(m.checksum) == 64 for m in migrations))
        self.assertEqual(pending_migrations(migrations, []), migrations)
        self.assertEqual(pending_migrations(migrations, [m.record for m in migrations]), [])

    def test_reject_changed_missing_or_future_migration(self):
        migrations = load_migrations()
        first = migrations[0]
        for history in [[(1, first.name, "0" * 64)], [(2, first.name, first.checksum)],
                        [m.record for m in migrations] + [(99, "future.sql", "a" * 64)]]:
            with self.subTest(history=history), self.assertRaises(MigrationError):
                pending_migrations(migrations, history)

    def test_reject_gap_and_empty_migration(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory / "0002_gap.sql").write_text("SELECT 1;")
            with self.assertRaises(MigrationError):
                load_migrations(directory)
            (directory / "0002_gap.sql").unlink()
            (directory / "0001_empty.sql").write_text(" ")
            with self.assertRaises(MigrationError):
                load_migrations(directory)

    def test_require_verified_tls_for_remote_and_explicit_connection(self):
        base = {"host": "db.example.invalid", "dbname": "projectx", "user": "migrator"}
        validate_connection_options({**base, "sslmode": "verify-full"})
        validate_connection_options({**base, "host": "127.0.0.1", "sslmode": "disable"})
        for bad in [{**base, "sslmode": "require"}, {**base, "sslmode": "disable"},
                    {**base, "sslmode": "verify-full", "hostaddr": "127.0.0.1"},
                    {**base, "sslmode": "verify-full", "host": "a,b"},
                    {**base, "sslmode": "verify-full", "service": "other"}]:
            with self.subTest(bad=bad), self.assertRaises(MigrationError):
                validate_connection_options(bad)


@unittest.skipUnless(os.environ.get("PROJECTX_TEST_DATABASE_URL"), "requires disposable real PostgreSQL")
class PostgresMigrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from psycopg.conninfo import conninfo_to_dict
        cls.dsn = os.environ["PROJECTX_TEST_DATABASE_URL"]
        options = conninfo_to_dict(cls.dsn)
        # These tests delete the application's schema. Never point them at a
        # shared environment, and require a deliberately named local test DB.
        if (options.get("host") not in ("127.0.0.1", "::1") or
                options.get("dbname") != "projectx_test"):
            raise RuntimeError("Tests require a disposable loopback projectx_test database")

    def setUp(self):
        with connect_database(self.dsn) as conn:
            conn.execute("DROP SCHEMA IF EXISTS projectx CASCADE")

    def test_fresh_apply_idempotence_and_identity_constraints(self):
        from psycopg.errors import CheckViolation, ForeignKeyViolation, UniqueViolation
        versions = [m.version for m in load_migrations()]
        self.assertEqual(apply_migrations(self.dsn), versions)
        self.assertEqual(apply_migrations(self.dsn), [])
        with connect_database(self.dsn) as conn:
            owner = conn.execute("INSERT INTO projectx.users(github_id) VALUES (123) RETURNING id").fetchone()[0]
            other = conn.execute("INSERT INTO projectx.users(github_id) VALUES (456) RETURNING id").fetchone()[0]
            conn.execute("INSERT INTO projectx.repositories VALUES (10, 'test/repo', DEFAULT)")
            conn.execute("INSERT INTO projectx.installation_grants(installation_id,repository_id,owner_id) VALUES (20,10,%s)", (owner,))
            for error, query, params in [
                (UniqueViolation, "INSERT INTO projectx.users(github_id) VALUES (123)", ()),
                (CheckViolation, "INSERT INTO projectx.users(github_id) VALUES (0)", ()),
                (ForeignKeyViolation, "INSERT INTO projectx.installation_grants(installation_id,repository_id,owner_id) VALUES (21,99,%s)", (owner,)),
                (UniqueViolation, "INSERT INTO projectx.installation_grants(installation_id,repository_id,owner_id) VALUES (20,10,%s)", (other,)),
            ]:
                with self.subTest(query=query), self.assertRaises(error):
                    with conn.transaction():
                        conn.execute(query, params)
            # PostgreSQL's PUBLIC role is not granted schema or table access.
            self.assertFalse(conn.execute("""
                SELECT EXISTS (
                  SELECT 1 FROM pg_namespace n, LATERAL aclexplode(n.nspacl) a
                  WHERE n.nspname='projectx' AND a.grantee=0
                )
            """).fetchone()[0])

    def test_concurrent_migrators_apply_once(self):
        expected = [m.version for m in load_migrations()]
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: apply_migrations(self.dsn), range(2)))
        self.assertEqual(sorted(results, key=len), [[], expected])

    def test_failed_upgrade_rolls_back_and_modified_history_refused(self):
        from psycopg.errors import UndefinedTable
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            first = sorted(MIGRATIONS.glob("*.sql"))[0]
            target = directory / first.name
            target.write_bytes(first.read_bytes())
            self.assertEqual(apply_migrations(self.dsn, directory), [1])
            next_file = directory / "0002_test_upgrade.sql"
            next_file.write_text("CREATE TABLE projectx.upgrade_test(id integer); SELECT * FROM projectx.missing;")
            with self.assertRaises(UndefinedTable):
                apply_migrations(self.dsn, directory)
            with connect_database(self.dsn) as conn:
                self.assertIsNone(conn.execute("SELECT to_regclass('projectx.upgrade_test')").fetchone()[0])
                self.assertEqual(conn.execute("SELECT count(*) FROM projectx.schema_migrations").fetchone()[0], 1)
            next_file.write_text("CREATE TABLE projectx.upgrade_test(id integer);")
            self.assertEqual(apply_migrations(self.dsn, directory), [2])
            self.assertEqual(apply_migrations(self.dsn, directory), [])
            target.write_text(target.read_text() + "\n-- changed after deployment")
            with self.assertRaises(MigrationError):
                apply_migrations(self.dsn, directory)


if __name__ == "__main__":
    unittest.main()

class BootstrapTests(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("PROJECTX_TEST_DATABASE_URL"), "requires disposable PostgreSQL")
    def test_bootstrap_collision_rollback_and_permissions(self):
        from psycopg import errors
        from database.bootstrap_dev import bootstrap, verify
        from psycopg.conninfo import conninfo_to_dict
        dsn = os.environ["PROJECTX_TEST_DATABASE_URL"]
        options = conninfo_to_dict(dsn)
        self.assertIn(options["host"], ("127.0.0.1", "::1"))
        self.assertEqual(options["dbname"], "projectx_test")
        with connect_database(dsn) as db, db.transaction(force_rollback=True):
            db.execute("DROP SCHEMA IF EXISTS projectx CASCADE")
            with db.transaction(force_rollback=True):
                db.execute("CREATE ROLE px_intake NOLOGIN")
                with self.assertRaises(errors.DuplicateObject), db.transaction():
                    bootstrap(db)
                self.assertEqual(db.execute(
                    "SELECT to_regnamespace('projectx'),to_regrole('px_web')"
                ).fetchone(), (None, None))
            self.assertEqual(bootstrap(db), [1, 2, 3, 4])
            with self.assertRaises(errors.DuplicateSchema), db.transaction():
                bootstrap(db)
            verify(db)
            db.execute("GRANT SELECT ON projectx.users TO px_intake")
            with self.assertRaises(MigrationError):
                verify(db)
