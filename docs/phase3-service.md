# Phase 3 investigation service

Phase 3 introduces an authenticated **internal** service and trusted-fixture worker without changing the existing reviewer. The implementation is incremental, with SQLite for single-host development and strict job contracts. Arbitrary repository/witness execution is not exposed.

## State and queue

A job is queued, running, completed, failed or cancelled. A completed job has a separate evidence verdict (reproduced, not_reproduced, inconclusive). SQLite WAL transactions serialize claims, enforce owner/idempotency uniqueness and persist transition events atomically. Attempt-specific random claim tokens fence stale completion; failed jobs may be retried up to three attempts. An interrupted worker fails its running attempts rather than automatically replaying external effects. This is not a distributed queue.

Only the fixed payment-python and payment-typescript synthetic fixtures are accepted. No user-selected filesystem paths, shell commands, source code or dependency installs enter the execution contract.
