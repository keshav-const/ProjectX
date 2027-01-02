"""Owner-scoped Supabase preflight. Never log a DSN or driver diagnostics."""
import hashlib
import os
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

from psycopg.conninfo import make_conninfo

from .migrate import connect_database, load_migrations, pending_migrations

# SHA-256 of the approved administrator username@session-host, excluding password.
TARGET = "b4595b9560d90c473ca40d2495f92d43510a57b4e50d049a5da3d29a7cffd611"


class Refused(Exception):
    pass


def verified_root():
    root = Path(__file__).with_name("supabase-root-2021.crt")
    if hashlib.sha256(root.read_bytes()).hexdigest() != "700723581420dd1ac98fd7e9ac529f0ef210eadcaf87fc868a3ad7d114c2f3b7":
        raise Refused("unexpected_ca_bundle")
    return str(root)


def target_dsn(raw):
    if not raw:
        raise Refused("missing_environment_secret")
    try:
        if any(c.isspace() for c in raw) or "#" in raw or raw.count("@") != 1:
            raise Refused("invalid_uri_or_unescaped_password")
        url = urlsplit(raw)
        if (url.scheme != "postgresql" or url.port != 5432 or url.path != "/postgres"
                or not url.username or not url.hostname or not url.password
                or url.query not in ("", "sslmode=verify-full")):
            raise Refused("expected_session_pooler_uri")
        if hashlib.sha256(f"{url.username}@{url.hostname}".encode()).hexdigest() != TARGET:
            raise Refused("unexpected_project_or_endpoint")
        if re.search(r"%(?![0-9a-fA-F]{2})", url.password):
            raise Refused("invalid_password_encoding")
        password = unquote(url.password, errors="strict")
        if any(ord(c) < 32 for c in password):
            raise Refused("invalid_password_encoding")
        return make_conninfo(host=url.hostname, port=5432, user=url.username, password=password,
                             dbname="postgres", sslmode="verify-full",
                             sslrootcert=verified_root(),
                             gssencmode="disable", application_name="projectx-dev-bootstrap")
    except ValueError:
        raise Refused("invalid_database_uri") from None


def preflight(dsn, *, check_roles=False):
    with connect_database(dsn) as db:
        db.execute("SET TRANSACTION READ ONLY")
        db.execute("SET LOCAL search_path = pg_catalog")
        db.execute("SET LOCAL statement_timeout = '10s'")
        if not db.pgconn.ssl_in_use:
            raise Refused("tls_required")
        if db.info.server_version < 160000:
            raise Refused("postgres_16_or_later_required")
        ok, roles, schema, ledger = db.execute("""
            SELECT current_database()='postgres' AND current_user='postgres',
                   rolcreaterole OR rolsuper, to_regnamespace('projectx') IS NOT NULL,
                   to_regclass('projectx.schema_migrations') IS NOT NULL
            FROM pg_roles WHERE rolname=current_user
        """).fetchone()
        if not ok or not roles:
            raise Refused("unexpected_admin_or_missing_role_administration")
        if schema and not ledger:
            raise Refused("unmanaged_projectx_schema")
        applied = db.execute("""SELECT version,name,checksum FROM projectx.schema_migrations
                                ORDER BY version""").fetchall() if ledger else []
        pending = pending_migrations(load_migrations(), applied)
        if check_roles:
            from .bootstrap_dev import verify
            verify(db)
            print("Role verification passed in a new read-only session.")
        print("Verified TLS, expected development endpoint and read-only SQL probe.")
        print(f"PostgreSQL major={db.info.server_version // 10000} applied={len(applied)} pending={len(pending)}")


def provision(dsn):
    from .bootstrap_dev import bootstrap
    preflight(dsn)
    with connect_database(dsn) as db, db.transaction():
        if not db.pgconn.ssl_in_use or not db.execute(
            "SELECT current_user='postgres' AND current_database()='postgres'"
        ).fetchone()[0]:
            raise Refused("unexpected_write_session")
        versions = bootstrap(db)
    print(f"Bootstrap committed migrations={len(versions)} groups=5 disabled_services=2")
    preflight(dsn, check_roles=True)


def main():
    try:
        dsn = target_dsn(os.environ.pop("PROJECTX_DATABASE_ADMIN_URL", ""))
        if os.environ.get("PROJECTX_DEV_OPERATION") == "bootstrap":
            provision(dsn)
        else:
            preflight(dsn, check_roles=os.environ.get("PROJECTX_DEV_OPERATION") == "verify")
    except Refused as error:
        print("Preflight refused", error.args[0])
        return 1
    except Exception as error:
        # Never serialize exception text, connection parameters, query rows or credentials.
        state = getattr(error, "sqlstate", None)
        code = state if isinstance(state,str) and re.fullmatch("[0-9A-Z]{5}",state) else "unavailable"
        message = str(error).lower()
        reason = "connection_or_schema"
        if "certificate" in message:
            reason = "certificate_validation"
        elif "password authentication" in message or "authentication failed" in message:
            reason = "authentication"
        elif "timeout" in message:
            reason = "timeout"
        elif "tenant or user" in message:
            reason = "pooler_routing"
        print(f"Database check failed category={reason} sqlstate={code}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
