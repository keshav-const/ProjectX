# Persistence decision — ProjectX V2

## The three choices are different layers

- **MongoDB** is the existing document database engine, accessed through Mongoose. Atlas is a managed MongoDB hosting service.
- **SQLite** is the embedded relational database used by the V2 private single-host investigation service. It is not the same database as MongoDB.
- **PostgreSQL** is a relational database engine with transactional SQL, constraints and JSONB. **Amazon RDS for PostgreSQL** is a managed deployment option for that engine, not a different relational model. A managed provider such as RDS, Supabase Postgres or Render Postgres can be chosen independently of schema design and application logic.

## What is actually stored today

| Store | Data and model | Why chosen / constraint |
| --- | --- | --- |
| MongoDB `users` | GitHub numeric provider ID (unique), internal ObjectId, profile fields, timestamps | Existing OAuth identity; stable ID linked to legacy reviewer ownership |
| MongoDB `repos` | user ObjectId, repository URL/name, branch, timestamps, embedded behavior cache | Owner-scoped read model with variable report content |
| MongoDB `analyses` | repository reference, scores, issue arrays, per-file runs, token usage, commit refs | Nested LLM-review data that is naturally fetched together; not the V2 queue or verification authority |
| SQLite `jobs.db` | jobs, immutable/idempotent requests, claim tokens, state transitions/events, GitHub inbox, installation revocations and index references | Small, durable single-host transactional prototype; one writer at a time and local disk/lease only |
| Private content-addressed filesystem | SHA-256 report blobs and retained bounded source indexes | Large immutable evidence kept out of mutable job records; integrity checked, no production attestation |

MongoDB is not inherently inconsistent: it supports unique indexes, validation, single-document atomic operations, and ACID multi-document transactions. The issue is matching our workload and enforcing relationships, not a blanket SQL-versus-NoSQL claim. See [MongoDB transactions](https://www.mongodb.com/docs/manual/core/transactions/).

## Why PostgreSQL is the recommended production core

The new investigation system has an explicitly relational structure: users own installation grants; grants authorize repositories; deliveries identify a repo and revision; jobs produce ordered attempts/events; reports reference immutable artifact digests. A database constraint and transaction should enforce the relationship as much as possible, rather than relying solely on app conventions.

| Requirement | MongoDB | PostgreSQL |
| --- | --- | --- |
| One account for each GitHub provider ID | Unique index (already used) | Unique constraint on provider and provider account ID |
| Repository/tenant/evidence relationships | ObjectId references, app-enforced cross-collection integrity, optional transactions | Foreign keys, composite unique keys and check constraints |
| Incoming webhook redelivery/idempotency | Unique indexes and transaction or single-document upsert | Unique delivery ID/body digest and transactionally inserted inbox row |
| Claiming work concurrently | Atomic document update with conditional claim, leases, separate event transaction | Row locking, `FOR UPDATE SKIP LOCKED`, conditional lease/fencing update and atomic event append |
| Timeline and metrics | Aggregation pipeline plus indexes; embedded data can be convenient | Indexed joins, window functions, group/aggregate queries; cost/latency and per-owner history |
| Variable AI output and hypotheses | Natural BSON document storage | JSONB with schema/version validation at application boundary; selective indexing |
| Evidence/artifacts | Store digest metadata; object storage for large/private artifacts | Same; do not store every large report as a single mutable row |

A Postgres worker can claim one eligible job with a short transaction, record an attempt and lease/fencing token and append an event. Commit before doing expensive execution, then finish with a conditional match on the token; stale workers cannot overwrite the active attempt. `SKIP LOCKED` is appropriate for a queue claim, not for a consistent analytical read. Retries, cancellation, quotas, indexing and lease reclamation still require application logic. See [PostgreSQL locking](https://www.postgresql.org/docs/current/sql-select.html) and [JSONB](https://www.postgresql.org/docs/18/datatype-json.html).

Illustrative target schema (not implemented):

```
users(id UUID PK, github_id UNIQUE, legacy_mongo_id UNIQUE NULL)
repositories(id UUID PK, github_repository_id UNIQUE, ...)
installation_grants(id, owner_id FK, repository_id FK, installation_id, revoked_at, ...)
webhook_deliveries(id, installation_grant_id FK, provider_delivery_id UNIQUE, body_digest UNIQUE, ...)
jobs(id, owner_id FK, repository_id FK, idempotency_key, state, lease_until, claim_token, ...)
job_attempts(id, job_id FK, attempt_number, ...)
job_events(id, job_id FK, sequence, state, created_at, ...)
artifacts(digest PK, storage_key, byte_count, schema_version, ...)
job_evidence(job_id FK, attempt_id FK, digest FK, verdict, ...)
hypotheses(id, job_id FK, revision_sha, validated_citations JSONB, proposal JSONB, ...)
```

Use owner-scoped service queries, possibly additional row-level policies after threat review. Foreign keys alone do not authorize access. Use explicit ownership/grant constraints, immutable object/digest identity, least-privilege DB roles, and transactional state transitions. JSONB is for bounded structured variable data, not a substitute for all normalized state. Large source and evidence stay in private object storage with SHA-256 references.

## RDS vs other managed options

If deploying production on AWS, **RDS PostgreSQL** is an appropriate managed engine: automated backups and point-in-time restore when configured, optional Multi-AZ failover, private VPC networking, maintenance/monitoring integration. These features still require configuration, security groups, credential rotation, connection pooling, restore tests and a budget. See [RDS backups](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_WorkingWithAutomatedBackups.html) and [Multi-AZ](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Concepts.MultiAZSingleStandby.html). An RDS instance is not intrinsically faster than MongoDB or other Postgres deployments; benchmark the actual workload. Supabase/Render-managed PostgreSQL or a local Docker Postgres for development can reduce early infrastructure complexity. Keep standard Postgres SQL/migrations to remain portable. No infrastructure purchase is authorized by this decision.

## Revised development order — fresh environment versus existing data

ADR-057 assumed a working legacy identity database and prioritized isolating live OAuth/webhook validation from a database migration. The owner subsequently reported that the original connection configuration was lost and questioned provisioning a fresh MongoDB solely for acceptance. Losing a connection string does **not** establish that the original data is gone or that it can be discarded.

**Recommended for a fresh V2 environment:** build and validate PostgreSQL persistence first, then perform real OAuth and webhook acceptance against that target. Do not provision a new MongoDB cluster merely as an intermediate step. This is a recommendation for the next implementation sequence, not a completed migration or authority to delete legacy data. Confirm whether the owner needs existing V1 users, repositories and review history before the cutover. If that data matters, recover a read-only export with owner approval and verify mappings; it need not block implementing the fresh target in CI. The current MongoDB + SQLite implementation remains runnable as a compatibility baseline.

### Staged work independent of external credentials

| Task | Scope and acceptance |
| --- | --- |
| 1. Identity boundary (implemented) | OAuth callbacks and the proof route depend on `IdentityStore`; the current Mongo adapter continues to resolve the same ObjectId. Credential-free regression tests cover upsert racing and negative identity proof. The legacy reviewer and hosted supervisor still have Mongo-specific dependencies. |
| 2. SQL schema and migrations | Versioned PostgreSQL migrations with unique immutable provider ID, stable app user ID, repository grants, installation revocations, deduplicated deliveries, jobs, attempts, events and digest references. Establish database and runtime roles separately; test migrations from empty and upgrade states against disposable real PostgreSQL in CI. |
| 3. SQL identity adapter | Implement atomic `INSERT ... ON CONFLICT ... RETURNING` preserving the same owner ID across concurrent logins. Test with generated profiles, DB unavailable, wrong-owner pair and duplicate identity; retain Auth.js OAuth and token isolation. Agree on legacy ObjectId mapping and session invalidation before changing owner identity format. |
| 4. SQL investigation storage | Reproduce SQLite semantics against real PostgreSQL: owner-scoped access, dedup, tombstones, hash collision handling, atomic transitions, claim/fencing/lease expiry, event order and cancellation. Test multiple independent DB connections and competing workers, stale completion, rollback and restart recovery. Never hold a database transaction during sandbox execution. |
| 5. Reviewer compatibility and hosted profile | Inventory all legacy `users`, `repos` and `analyses` routes and queries. Port them to SQL/JSONB where practical or retain an explicitly separate legacy feature pending migration; do not silently make the reviewer unusable. Update hosted preflight, DB identity proof, grant owner validation, secrets, retention, and runbook together. Validate the production image without owner secrets. |
| 6. Real acceptance | Owner provisions only the selected target dev database, hosted intake-only endpoint and separate OAuth App. Verify actual consent, persisted same-owner login twice, exact owner grant, authentic GitHub delivery and dedup, authenticated inbox isolation and durable restart where configured. Run the live App delivery metadata check. Existing real static source acquisition remains accepted. |

The disposable DB test environment may use generated CI-only credentials; no Atlas, RDS or owner OAuth secrets are needed to write or test SQL migrations, services, or deterministic policy code. A real DB engine (not mocked SQL responses) is needed to prove concurrency/constraint semantics. Do not enable an automatic in-memory fallback if the target database is down. No public execution or arbitrary generated witness is authorized by this sequencing change.

### Remaining legacy migration and production gates

- Preserve stable ownership. Map existing Mongo ObjectId and immutable GitHub ID exactly once, including grants, job owner references and reviewer history. Verify counts, duplicates, ownership, report equality, artifact digests and history queries on an operator-approved backup/export. Require maintenance cutover, rollback and backup/restore tests; do not dual-write without a reconciliation/outbox design.
- Move private immutable evidence to object storage before multi-host deployment; verify digest integrity, retention and access control. Keep large logs/source archives out of JSONB.
- Test representative SQL workloads, indexes, connection limits, latency and contention; consider a separate job broker only when DB-backed scheduling is insufficient. PostgreSQL alone does not solve multi-host sandbox orchestration, quotas or security isolation.
- Select managed hosting only when needed; RDS PostgreSQL is one option, not a prerequisite. No new paid service is authorized.

**Current implementation:** MongoDB remains the only configured application identity/reviewer adapter; SQLite remains the investigation store. The first migration seam is implemented. PostgreSQL, fresh target provisioning, SQL queue semantics, actual OAuth and actual webhook acceptance are not yet implemented or verified. Until the new hosted profile is tested, the original Mongo-specific runbook is a compatibility path, not a directive to provision a temporary database.
