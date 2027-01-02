"""Fresh development database only. The caller owns the transaction."""
from pathlib import Path

from .migrate import MigrationError, apply_in_transaction, load_migrations, pending_migrations

GROUPS = ("projectx_identity", "projectx_intake", "projectx_indexer",
          "projectx_jobs_api", "projectx_worker")
SERVICES = ("px_web", "px_intake")


def verify(db):
    history = db.execute(
        "SELECT version,name,checksum FROM projectx.schema_migrations ORDER BY version"
    ).fetchall()
    if pending_migrations(load_migrations(), history):
        raise MigrationError("Incomplete development history")
    roles = db.execute("""
        SELECT rolname FROM pg_roles WHERE rolname = ANY(%s)
          AND NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)
          AND NOT rolcanlogin AND has_schema_privilege(oid,'projectx','USAGE')
          AND NOT has_schema_privilege(oid,'projectx','CREATE')
          AND NOT has_table_privilege(oid,'projectx.schema_migrations','SELECT,INSERT,UPDATE,DELETE')
    """, (list(GROUPS + SERVICES),)).fetchall()
    if len(roles) != len(GROUPS + SERVICES):
        raise MigrationError("Unexpected bootstrap role privileges")
    for user, group in zip(SERVICES, GROUPS[:2]):
        memberships = db.execute("""
            SELECT r.rolname FROM pg_auth_members m JOIN pg_roles r ON r.oid=m.roleid
            WHERE m.member = %s::regrole
        """, (user,)).fetchall()
        if memberships != [(group,)]:
            raise MigrationError("Unexpected service membership")
    if not db.execute("""
        SELECT has_column_privilege('px_web','projectx.users','github_id','INSERT')
          AND NOT has_any_column_privilege('px_intake','projectx.users','SELECT,INSERT,UPDATE')
          AND has_table_privilege('px_intake','projectx.webhook_deliveries','INSERT')
          AND NOT has_any_column_privilege('px_web','projectx.webhook_deliveries','SELECT,INSERT')
          AND has_table_privilege('projectx_indexer','projectx.repo_indexes','INSERT')
          AND has_column_privilege('projectx_jobs_api','projectx.jobs','request','INSERT')
          AND has_column_privilege('projectx_worker','projectx.jobs','claim_token','UPDATE')
          AND NOT EXISTS (
            SELECT FROM pg_roles WHERE rolname IN ('anon','authenticated','service_role')
              AND has_schema_privilege(oid,'projectx','USAGE'))
          AND (SELECT count(*) FROM pg_tables WHERE schemaname='projectx') = 15
    """).fetchone()[0]:
        raise MigrationError("Development grants or tables incorrect")


def bootstrap(db):
    versions = apply_in_transaction(db, load_migrations(), fresh=True)
    db.execute(Path(__file__).with_name("runtime_roles.sql").read_text(), prepare=False)
    # No password transfer through CI. Owner activates each role at deployment.
    db.execute("CREATE ROLE px_web NOLOGIN INHERIT IN ROLE projectx_identity")
    db.execute("CREATE ROLE px_intake NOLOGIN INHERIT IN ROLE projectx_intake")
    verify(db)
    return versions
