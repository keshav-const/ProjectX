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

## Incremental plan and migration gates

1. **Now:** complete owner-provisioned actual OAuth/Mongo identity and webhook acceptance using a new isolated Mongo development database. Retain SQLite in the intake-only hosted test; a mounted volume is necessary for durable restarts. Do not rewrite working OAuth or queue modules simply to change a provider.
2. **Before distributed workers / hosted execution:** design Postgres relational schema and migrations for SQLite store, verify transaction semantics, row claims/fencing, retries/cancellation, event sequencing, webhook dedup, tombstones, owner constraints, concurrent workers and restart recovery. Run tests against real Postgres and benchmark representative load/connection limits.
3. Preserve stable owner identity: map existing Mongo ObjectId and immutable GitHub ID to the SQL identity exactly once. Verify counts, duplicate detection and grant mapping on an operator-approved export. Until migration, do not silently change owner IDs or add broad grants. Do not dual-write across Mongo and Postgres without a reconciliation/outbox strategy.
4. Plan migration of legacy nested reviewer history to structured Postgres + JSONB only if it simplifies long-term operations. Validate report equality, history queries and ownership. Use a maintenance cutover with backup/restore and rollback checks; avoid maintaining two permanent primary databases if a single Postgres core suffices.
5. Move private immutable evidence to object storage before multi-host deployment; verify digest, access control, retention and provenance. Benchmark Postgres vs Mongo for actual queries; consider dedicated queue infrastructure only when DB-based scheduling is insufficient.

**Decision:** MongoDB stays for existing auth/review during acceptance; PostgreSQL is the recommended future transactional source of truth for investigation state. RDS PostgreSQL is a strong production hosting option if AWS deployment and budget are selected. No live database migration, new paid RDS service, or production deployment has been performed.
