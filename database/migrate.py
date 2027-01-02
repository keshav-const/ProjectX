"""Apply the trusted, versioned ProjectX SQL migrations as an operator.

The application does not run DDL at startup. The migration role is distinct
from runtime roles. No database credentials or raw driver errors are printed.
"""
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import re
import sys

MIGRATIONS = Path(__file__).resolve().parent / "migrations"
NAME = re.compile(r"([0-9]{4})_[a-z][a-z0-9_]*\.sql")
# ProjectX-specific, database-local transaction lock; other products must not
# reuse this value. It serializes initial schema creation and migration updates.
LOCK_ID = 0x50524F4A45435458


class MigrationError(Exception):
    pass


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    checksum: str
    sql: str

    @property
    def record(self):
        return (self.version, self.name, self.checksum)


def load_migrations(directory: Path = MIGRATIONS) -> list[Migration]:
    files = sorted(directory.glob("*.sql"))
    if not files:
        raise MigrationError("No migrations found")
    migrations = []
    for expected, path in enumerate(files, start=1):
        match = NAME.fullmatch(path.name)
        if not match or int(match.group(1)) != expected:
            raise MigrationError("Migration filenames must form a contiguous numbered history")
        raw = path.read_bytes()
        sql = raw.decode("utf-8")
        if not sql.strip():
            raise MigrationError("Empty migration")
        migrations.append(Migration(expected, path.name, hashlib.sha256(raw).hexdigest(), sql))
    return migrations


def pending_migrations(migrations: list[Migration], applied: list[tuple]) -> list[Migration]:
    expected = [migration.record for migration in migrations]
    if applied != expected[:len(applied)] or len(applied) > len(expected):
        raise MigrationError("Applied migration history diverges from the repository")
    return migrations[len(applied):]


def validate_connection_options(options: dict[str, str]) -> None:
    # A single explicit host/database/user; do not permit libpq service
    # indirection, alternate hostaddr routing or implicit local defaults.
    if ("service" in options or "hostaddr" in options or
            not options.get("host") or "," in options["host"] or
            not options.get("dbname") or not options.get("user")):
        raise MigrationError("Use an explicit single-host database connection")
    host, sslmode = options["host"], options.get("sslmode")
    if host in ("127.0.0.1", "::1", "localhost"):
        if sslmode not in ("disable", "verify-full"):
            raise MigrationError("Specify sslmode=disable for local tests or verify-full for TLS")
    elif sslmode != "verify-full":
        raise MigrationError("Remote database connections require sslmode=verify-full")


def connect_database(dsn: str):
    import psycopg
    from psycopg.conninfo import conninfo_to_dict

    if not dsn:
        raise MigrationError("Database connection is required")
    if os.environ.get("PGSERVICE") or os.environ.get("PGHOSTADDR"):
        raise MigrationError("Unset PGSERVICE and PGHOSTADDR before connecting")
    options = conninfo_to_dict(dsn)
    validate_connection_options(options)
    return psycopg.connect(dsn, connect_timeout=5)


def apply_migrations(dsn: str, directory: Path = MIGRATIONS) -> list[int]:
    migrations = load_migrations(directory)
    with connect_database(dsn) as conn:
        with conn.transaction():
            return apply_in_transaction(conn, migrations)


def apply_in_transaction(conn, migrations: list[Migration], *, fresh=False) -> list[int]:
    """Caller owns the transaction, including any following permission checks."""
    # All schema work, including the ledger, is serialized and atomic.
    # Schema-qualified SQL excludes unexpected objects in search_path.
    conn.execute("SET LOCAL search_path = pg_catalog")
    conn.execute("SET LOCAL lock_timeout = '10s'")
    conn.execute("SET LOCAL statement_timeout = '60s'")
    if conn.info.server_version < 160000:
        raise MigrationError("PostgreSQL 16 or newer is required")
    conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_ID,))
    conn.execute("CREATE SCHEMA projectx" if fresh else "CREATE SCHEMA IF NOT EXISTS projectx")
    conn.execute("REVOKE ALL ON SCHEMA projectx FROM PUBLIC")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS projectx.schema_migrations (
          version integer PRIMARY KEY CHECK (version > 0),
          name text NOT NULL UNIQUE,
          checksum text NOT NULL CHECK (checksum ~ '^[a-f0-9]{64}$'),
          applied_at timestamptz NOT NULL DEFAULT now()
        )
    """)
    conn.execute("REVOKE ALL ON projectx.schema_migrations FROM PUBLIC")
    applied = conn.execute(
        "SELECT version, name, checksum FROM projectx.schema_migrations ORDER BY version"
    ).fetchall()
    pending = pending_migrations(migrations, applied)
    for migration in pending:
        # Repository-controlled SQL, never user-provided SQL. Migrations
        # must not contain transaction control or nontransactional DDL.
        conn.execute(migration.sql, prepare=False)
        conn.execute(
            "INSERT INTO projectx.schema_migrations(version,name,checksum) VALUES (%s,%s,%s)",
            migration.record,
        )
    return [migration.version for migration in pending]


def main() -> int:
    try:
        applied = apply_migrations(os.environ.get("PROJECTX_MIGRATION_DATABASE_URL", ""))
    except Exception as exc:
        # Do not print raw driver details (they may include endpoints or data).
        state = getattr(exc, "sqlstate", None)
        if isinstance(exc, MigrationError):
            print(f"Migration refused: {exc}", file=sys.stderr)
        else:
            print(f"Migration failed ({type(exc).__name__}, SQLSTATE {state or 'unavailable'})", file=sys.stderr)
        return 1
    print("Applied migrations:", ", ".join(map(str, applied)) if applied else "none (already current)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
