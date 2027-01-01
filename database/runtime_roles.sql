-- One-time operator bootstrap after migrations in a dedicated development DB.
-- Requires role administration. Existing role names deliberately abort creation.
-- Run with transaction control supplied by the caller. No login or passwords.
CREATE ROLE projectx_identity NOLOGIN;
CREATE ROLE projectx_intake NOLOGIN;
CREATE ROLE projectx_indexer NOLOGIN;
CREATE ROLE projectx_jobs_api NOLOGIN;
CREATE ROLE projectx_worker NOLOGIN;
GRANT USAGE ON SCHEMA projectx TO projectx_identity, projectx_intake, projectx_indexer,
    projectx_jobs_api, projectx_worker;

GRANT SELECT (id,github_id,login,name,email,avatar_url),
      INSERT (github_id,login,name,email,avatar_url),
      UPDATE (login,name,email,avatar_url,updated_at)
    ON projectx.users TO projectx_identity;

GRANT SELECT ON projectx.installation_grants,projectx.repositories,projectx.webhook_deliveries,
    projectx.github_installation_revocations,projectx.github_repository_revocations
    TO projectx_intake,projectx_indexer;
GRANT INSERT ON projectx.webhook_deliveries,projectx.github_installation_revocations,
    projectx.github_repository_revocations TO projectx_intake;
GRANT SELECT,INSERT,UPDATE(artifact_digest,indexed_at) ON projectx.repo_indexes TO projectx_indexer;
GRANT SELECT ON projectx.repo_indexes TO projectx_jobs_api;
GRANT SELECT,INSERT ON projectx.artifacts TO projectx_worker,projectx_indexer;

GRANT SELECT,INSERT(owner_id,idempotency_key,request,request_hash,fixture),
    UPDATE(status,cancel_requested,updated_at,error_code)
    ON projectx.jobs TO projectx_jobs_api;
GRANT SELECT,UPDATE(status,attempt,claim_token,lease_until,updated_at,error_code,verdict,artifact_digest)
    ON projectx.jobs TO projectx_worker;
GRANT SELECT,INSERT,UPDATE(status,finished_at) ON projectx.job_attempts TO projectx_worker;
GRANT INSERT ON projectx.job_events TO projectx_worker, projectx_jobs_api;
GRANT SELECT ON projectx.job_events TO projectx_jobs_api;
GRANT USAGE ON SEQUENCE projectx.job_events_sequence_seq TO projectx_worker,projectx_jobs_api;

-- Private fixture review only. Hosted intake has no review access.
GRANT SELECT ON projectx.fixture_reviews,projectx.fixture_decisions TO projectx_jobs_api,projectx_worker;
GRANT INSERT(review_id,owner_id,manifest_digest,decision) ON projectx.fixture_decisions TO projectx_jobs_api;
GRANT INSERT(owner_id,fixture,manifest,manifest_digest) ON projectx.fixture_reviews TO projectx_worker;
GRANT SELECT,INSERT(review_id) ON projectx.fixture_redemptions TO projectx_worker;
