# PostgreSQL development and deployment

## Decision and boundaries

The owner approved PostgreSQL as the V2 target, with Supabase for shared development and RDS PostgreSQL as a possible later production deployment. Native local PostgreSQL and disposable CI PostgreSQL are equivalent engine targets for our standard SQL. The opt-in SQL runtime is tested on disposable PostgreSQL. The shared Supabase development database is provisioned. Legacy MongoDB and SQLite remain the defaults. No hosted execution is authorized.

- Use PostgreSQL 16 or newer, starting with a 16/17 CI matrix. Verify the managed instance's actual major version before connecting.
- Keep ProjectX tables in the private, explicitly qualified `projectx` schema. No Supabase Auth, PostgREST, public API schema, custom extensions, RDS-specific SQL, hosted-only triggers or proprietary database SDKs. Auth.js remains the identity provider integration.
- Use native PostgreSQL drivers, parameterized queries and checked-in SQL migrations. A thin adapter preserves existing TypeScript/Python boundary contracts; do not make ORM-generated schema the only migration source.
- Separate migration credentials from the restricted runtime roles below. Apply grants after the schema migrations.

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
python -m pip install -r requirements-postgres.txt -r requirements-service.txt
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

For any additional environment, create a dedicated development project. Use standard database credentials, not the Supabase service-role or anon API key. For long-running services prefer a direct connection where IPv6 is supported, or Supabase's session pooler for IPv4-only hosts. For migrations, use direct or session-preserving connectivity, not transaction pooling; the latter restricts session features and prepared statements. Use TLS certificate verification (`sslmode=verify-full`, trusted CA file/system configuration) for remote migration URLs. Never paste credentials into chat or commit them. Do not expose the private schema through the Supabase API. Review provider-specific default grants and create separate least-privilege role(s) before runtime access.

See [Supabase connection modes](https://supabase.com/docs/guides/database/connecting-to-postgres), [pooling](https://supabase.com/docs/guides/database/connecting-to-postgres/pooling-and-limits), and [RDS PostgreSQL](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/CHAP_PostgreSQL.html).

When moving to RDS, first choose a compatible supported engine version; run migrations on a disposable target and rehearse export/restore of only the ProjectX schema and appropriate data. Standard PostgreSQL `pg_dump` and `pg_restore` can move schema/data; ownership, roles, grants, database-specific settings, secrets, CA trust and network access need separate handling. Use a maintenance cutover or replication strategy appropriate to downtime/data size, reconcile counts, IDs, constraints, migration ledger, grants, job state and artifact digests, then switch the application connection URL. Test rollback and recovery before production. Do not blindly restore Supabase's internal schemas to RDS, and do not treat a full-provider export as a complete ProjectX migration. See [pg_dump](https://www.postgresql.org/docs/17/app-pgdump.html) and [pg_restore](https://www.postgresql.org/docs/17/app-pgrestore.html).

## Current schema foundation

`0001_identity_and_grants.sql` establishes stable application UUIDs, unique numeric GitHub IDs, optional unique legacy ObjectId mapping, canonical GitHub repository IDs and one approved owner per installation/repository pair. The provider ID is immutable by application contract; the SQL identity adapter must upsert by GitHub ID and never replace an existing owner UUID. The database constrains uniqueness and existing references but does not yet enforce the full grant/revocation lifecycle or authorize reads on its own.

Preserve V1 until the owner decides whether to migrate existing history. Use the [SQL hosted setup](phase3-hosted-setup.md) for a fresh owner acceptance environment.

`0002_webhook_and_artifact_metadata.sql` adds the signed intake records, monotonic revocation tombstones, content-addressed artifact metadata, and indexes referencing the exact PR delivery owner and pinned revisions. The generated `commit_sha` chooses the immutable base/head rather than trusting a separate caller value. The first migration passed on PostgreSQL 16 and 17 in [CI run 52994734244](https://github.com/keshav-const/ProjectX/actions/runs/52994734244). The inbox shares the existing signature parser and stores revocations in PostgreSQL.

`0003_fixture_jobs_and_events.sql` defines the existing two-fixture queue, attempts/claim-token relationship, lease metadata, verdict/evidence reference, and cursor events. A job cannot be marked completed without a known verdict and existing artifact metadata. A running job needs an active attempt/claim and lease. Real-engine probes include invalid state/foreign keys and two transactions contending for the queue with `FOR UPDATE SKIP LOCKED`. The SQL worker verifies artifact bytes before completion and rejects expired attempts. Migration 0002 passed on both engine versions in [run 52995103446](https://github.com/keshav-const/ProjectX/actions/runs/52995103446).

**Validated foundation:** [CI run 52995520097](https://github.com/keshav-const/ProjectX/actions/runs/52995520097) on `68bc69a` passed 12/12 tests on each PostgreSQL 16 and 17, including incremental upgrades, ownership, revision and evidence constraints, and the competing SQL claim probe. Existing application and service regressions passed (37 application, 33 service passed and one gated live runsc skipped). The later runtime adapters are covered by the tests below. Live hosted acceptance remains pending.

`0004_fixture_reviews.sql` binds the fixed fixture preview, decision and one-time redemption to the reviewed owner and digest. See [private approval procedure](phase4-planner.md#durable-review-of-fixed-fixtures).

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

## Shared development state on 2027-01-02

[Provisioning evidence](https://github.com/keshav-const/ProjectX/actions/runs/53282976391) confirms verified session pooler TLS on 5432, PostgreSQL 17, four committed checksummed migrations, 14 application tables plus the ledger, five permission groups and two inactive service accounts. A fresh connection checked the result. Skip initial migration and runtime_roles.sql on this project. Never use the disposable test URL variable here.

The supabase-dev environment secret PROJECTX_DATABASE_ADMIN_URL was for setup only. Remove it after verification. Rotate any exposed administrator password. The workflow's final push performs a read-only check once. To repeat before activation from a trusted operator shell, supply the admin URL privately, install requirements-postgres.txt and run `PROJECTX_DEV_OPERATION=verify python -m database.supabase_dev`. After enabling logins omit the operation for a read-only history probe. The initial grant check intentionally requires disabled accounts. Do not rerun bootstrap for upgrades.

### Activate only when the hosting environment is ready

Using a trusted interactive psql admin session over verified TLS, run each command separately. The password prompts avoid storing passwords in SQL history. Generate different random passwords and keep them in a password manager.

```text
\password px_web
\password px_intake
ALTER ROLE px_web LOGIN;
ALTER ROLE px_intake LOGIN;
```

Use the Supabase Session pooler URI template from Connect for each account. Replace only the username prefix postgres before the project reference with px_web for PROJECTX_IDENTITY_DATABASE_URL or px_intake for PROJECTX_INTAKE_DATABASE_URL. Use the corresponding percent-encoded password, retain the project suffix, port 5432 and /postgres, and append ?sslmode=verify-full. Store both privately in the hosting dashboard. Follow [hosted acceptance](phase3-hosted-setup.md) for OAuth and webhooks. To suspend future logins, use ALTER ROLE with NOLOGIN for each account and drain existing sessions.
