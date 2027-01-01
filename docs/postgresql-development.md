# PostgreSQL development and deployment

## Decision and boundaries

The owner approved PostgreSQL as the V2 target, with Supabase for shared development and RDS PostgreSQL as a possible later production deployment. Native local PostgreSQL and disposable CI PostgreSQL are equivalent engine targets for our standard SQL. No external database has been created or connected; the existing Mongo/SQLite paths remain active. No hosted execution is authorized.

- Use PostgreSQL 16 or newer, starting with a 16/17 CI matrix. Verify the managed instance's actual major version before connecting.
- Keep ProjectX tables in the private, explicitly qualified `projectx` schema. No Supabase Auth, PostgREST, public API schema, custom extensions, RDS-specific SQL, hosted-only triggers or proprietary database SDKs. Auth.js remains the identity provider integration.
- Use native PostgreSQL drivers, parameterized queries and checked-in SQL migrations. A thin adapter preserves existing TypeScript/Python boundary contracts; do not make ORM-generated schema the only migration source.
- Separate migration credentials (DDL) from the future runtime credentials (only required DML on specific tables and sequences). The current foundation does not yet provision the application roles, expose data through a browser, or enable PostgreSQL-backed authentication.

| Environment | Purpose | Notes |
| --- | --- | --- |
| Local PostgreSQL | Offline development, debugging, migrations | Native install or one PostgreSQL container; minimal footprint compared with the full Supabase stack, but still uses local RAM/disk. Developer owns updates/backups. |
| Disposable CI PostgreSQL | Repeatable engine-level correctness | Separate database per workflow job. Synthetic records and test-only credentials; no remote user data or provider secrets. |
| Supabase hosted PostgreSQL | Shared development / initial acceptance | Remote DB avoids the Mac's database memory overhead. HTTPS/TLS and connection limits matter; use the dashboard's direct or session-pooler host for persistent backends. |
| RDS for PostgreSQL | Potential AWS production deployment | AWS-managed instance in VPC with security groups, backups/restore, scaling and optional Multi-AZ. Engine migration still needs tested data transfer and network/role configuration. |

## Local or CI migration commands

Install the **separate** opt-in migration dependency into a Python environment:

```sh
python -m venv .venv-postgres
source .venv-postgres/bin/activate
python -m pip install -r requirements-postgres.txt
```

For a disposable local DB, create the database and role with your local PostgreSQL administration tool. Connection URI pattern (placeholders, not shared credentials):

```text
postgresql://MIGRATOR:PASSWORD@127.0.0.1:5432/projectx_test?sslmode=disable
```

Set `PROJECTX_MIGRATION_DATABASE_URL` in the operator's environment using that URL, then run from the repository root:

```sh
python -m database.migrate
python -m database.migrate
python -m unittest database.tests.test_migrations -v
```

The second apply should report none. For integration tests, set `PROJECTX_TEST_DATABASE_URL` to a **disposable** loopback database named `projectx_test` only; the tests deliberately drop the `projectx` schema. Never use a shared development database. The tests without this variable run only credential-free history/configuration checks. GitHub Actions supplies a separate temporary DB automatically.

The migration runner applies ordered UTF-8 SQL files with the SHA-256 of the exact file bytes, validates the entire applied history, serializes concurrent migrations with a transaction-scoped advisory lock, and commits DDL and ledger atomically. The operator—not the application—runs it. Add new numbered files; never edit applied migration bytes. SQL files may not contain manual transaction control or nontransactional DDL. Reject unknown or altered history rather than guessing/repairing it. Backup and test upgrades before running against persistent data.

## Supabase and then RDS

No need to provide credentials until SQL adapters and the hosted configuration are validated. When we are ready, create one dedicated development project in Supabase. Use standard database credentials, not the Supabase service-role or anon API key. For long-running services prefer a direct connection where IPv6 is supported, or Supabase's session pooler for IPv4-only hosts. For migrations, use direct or session-preserving connectivity, not transaction pooling; the latter restricts session features and prepared statements. Use TLS certificate verification (`sslmode=verify-full`, trusted CA file/system configuration) for remote migration URLs. Never paste credentials into chat or commit them. Do not expose the private schema through the Supabase API. Review provider-specific default grants and create separate least-privilege role(s) before runtime access.

See [Supabase connection modes](https://supabase.com/docs/guides/database/connecting-to-postgres), [pooling](https://supabase.com/docs/guides/database/connecting-to-postgres/pooling-and-limits), and [RDS PostgreSQL](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/CHAP_PostgreSQL.html).

When moving to RDS, first choose a compatible supported engine version; run migrations on a disposable target and rehearse export/restore of only the ProjectX schema and appropriate data. Standard PostgreSQL `pg_dump` and `pg_restore` can move schema/data; ownership, roles, grants, database-specific settings, secrets, CA trust and network access need separate handling. Use a maintenance cutover or replication strategy appropriate to downtime/data size, reconcile counts, IDs, constraints, migration ledger, grants, job state and artifact digests, then switch the application connection URL. Test rollback and recovery before production. Do not blindly restore Supabase's internal schemas to RDS, and do not treat a full-provider export as a complete ProjectX migration. See [pg_dump](https://www.postgresql.org/docs/17/app-pgdump.html) and [pg_restore](https://www.postgresql.org/docs/17/app-pgrestore.html).

## Current schema foundation

`0001_identity_and_grants.sql` establishes stable application UUIDs, unique numeric GitHub IDs, optional unique legacy ObjectId mapping, canonical GitHub repository IDs and one approved owner per installation/repository pair. The provider ID is immutable by application contract; the SQL identity adapter must upsert by GitHub ID and never replace an existing owner UUID. The database constrains uniqueness and existing references but does not yet enforce the full grant/revocation lifecycle or authorize reads on its own.

Next: verify actual PostgreSQL CI, add the intake/queue/evidence schema, implement and test SQL adapters and least-privilege runtime roles. Preserve V1 until the owner decides whether to migrate its existing history. Do not set a PostgreSQL URL in the current Mongo-specific hosted container.

`0002_webhook_and_artifact_metadata.sql` adds the signed intake records, monotonic revocation tombstones, content-addressed artifact metadata, and indexes referencing the exact PR delivery owner and pinned revisions. The generated `commit_sha` chooses the immutable base/head rather than trusting a separate caller value. The first migration passed on PostgreSQL 16 and 17 in [CI run 52994734244](https://github.com/keshav-const/ProjectX/actions/runs/52994734244). The next migration has separate real-engine upgrade/constraint tests. Runtime signature verification, revocation transactions, authorization, and all database adapters are still required before serving these tables.

`0003_fixture_jobs_and_events.sql` defines the existing two-fixture queue, attempts/claim-token relationship, lease metadata, verdict/evidence reference, and cursor events. A job cannot be marked completed without a known verdict and existing artifact metadata. A running job needs an active attempt/claim and lease. Real-engine probes include invalid state/foreign keys and two transactions contending for the queue with `FOR UPDATE SKIP LOCKED`. Full worker semantics and artifact byte verification still require the runtime adapters and tests. Migration 0002 passed on both engine versions in [run 52995103446](https://github.com/keshav-const/ProjectX/actions/runs/52995103446).

**Validated foundation:** [CI run 52995520097](https://github.com/keshav-const/ProjectX/actions/runs/52995520097) on `68bc69a` passed 12/12 tests on each PostgreSQL 16 and 17, including incremental upgrades, ownership, revision and evidence constraints, and the competing SQL claim probe. Existing application and service regressions passed (37 application, 33 service passed and one gated live runsc skipped). Next milestone is actual SQL-backed identity and runtime adapters with their role/authorization/transaction tests; live hosted acceptance remains pending.

## Fresh identity runtime

For the owner-only acceptance process select `PROJECTX_PERSISTENCE=postgres`, `PROJECTX_HOSTED_ACCEPTANCE=1` and provide the private `PROJECTX_IDENTITY_DATABASE_URL`. Use a direct or session connection with `?sslmode=verify-full` and trusted server CA. Only loopback development permits disable. The Node adapter accepts only sslmode in the query. Rotate AUTH_SECRET at cutover and sign in again. Existing reviewer history stays on the legacy profile. No automatic backfill or database fallback occurs.

After migrating a disposable loopback projectx_test database, set PROJECTX_TEST_DATABASE_URL to that test URI and run `node --test tests/postgres-identity.test.mjs`. The real test writes generated profiles. It runs alongside the PostgreSQL matrix.

## Signed inbox

The configured grant and SQL grant must agree on installation, repository, owner UUID and repository name. The service stores bounded event metadata and a body digest. A signed removal, suspension or deletion persists even across restarts. Replaying a prior event cannot restore access. Run `python -m unittest database.tests.test_runtime -v` only against the disposable test database described above. These tests recreate the projectx schema.

## Fixture worker

For private development only, the worker selects `PROJECTX_PERSISTENCE=postgres` and its own `PROJECTX_WORKER_DATABASE_URL`. Use the same private artifact root as the API, separate from any SQLite deployment. The worker refuses intake-only mode. Run `python -m investigation_service.worker --once` only for the existing trusted fixtures. File writes precede the final database transaction, so failures can leave unreferenced files. Keep the SQLite cleanup tool away from this root. A crashed claim waits up to 30 minutes for expiry plus the next recovery scan. The database clock controls expiry. Never run the owner-only hosted acceptance image as a worker.

## Private API and indexing

Select `PROJECTX_PERSISTENCE=postgres` with `PROJECTX_INTAKE_DATABASE_URL` in FastAPI. For private fixture development only, this login additionally needs the API grants. The separate operator indexer uses `PROJECTX_INDEX_DATABASE_URL`. Use one new private PROJECTX_SERVICE_ROOT per deployment, shared by the API, indexer and worker on the same host. The .postgres-storage marker prevents accidental SQLite reuse or cleanup. Keep legacy roots separate. PostgreSQL hosted intake disables context and job access. Use the dedicated operator workflow for static source acquisition.

## Restricted runtime identities

On a fresh dedicated development project, apply migrations first. As the database administrator run `psql -X --single-transaction -v ON_ERROR_STOP=1 -f database/runtime_roles.sql` with the target supplied privately through libpq configuration. The script creates five NOLOGIN roles once. Name conflicts should be inspected before proceeding. No passwords are stored. Create separate non-owner LOGIN users using private administrative tooling. Grant membership as follows.

| Process | Membership | Variable |
| --- | --- | --- |
| OAuth web | projectx_identity | PROJECTX_IDENTITY_DATABASE_URL |
| Hosted private intake | projectx_intake | PROJECTX_INTAKE_DATABASE_URL |
| Private development API | projectx_intake and projectx_jobs_api | PROJECTX_INTAKE_DATABASE_URL |
| Offline static indexer | projectx_indexer | PROJECTX_INDEX_DATABASE_URL |
| Private trusted worker | projectx_worker | PROJECTX_WORKER_DATABASE_URL |

Do not give hosted intake the private API role. Do not reuse a migration login, grant role administration, or expose the projectx schema through a public data API. Database permissions separate processes. Owner isolation within each service remains enforced in application queries. Use trusted direct or session connections. Keep the migration URL outside both application processes.
