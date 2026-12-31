-- Database foundation for the existing fixture-only job contract. This does
-- not enable a worker, arbitrary executable inputs or any hosted execution.
CREATE TABLE projectx.jobs (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id uuid NOT NULL REFERENCES projectx.users(id),
    idempotency_key text NOT NULL CHECK (idempotency_key ~ '^[A-Za-z0-9_-]{8,128}$'),
    request jsonb NOT NULL CHECK (jsonb_typeof(request) = 'object'),
    request_hash text NOT NULL CHECK (request_hash ~ '^[a-f0-9]{64}$'),
    fixture text NOT NULL CHECK (fixture IN ('payment-python', 'payment-typescript')),
    status text NOT NULL DEFAULT 'queued'
        CHECK (status IN ('queued', 'running', 'completed', 'failed', 'cancelled')),
    attempt smallint NOT NULL DEFAULT 0 CHECK (attempt BETWEEN 0 AND 3),
    claim_token uuid,
    lease_until timestamptz,
    cancel_requested boolean NOT NULL DEFAULT false,
    verdict text CHECK (verdict IN ('reproduced', 'not_reproduced', 'inconclusive')),
    artifact_digest text REFERENCES projectx.artifacts(digest),
    error_code text CHECK (error_code ~ '^[a-z0-9_]{1,64}$'),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (owner_id, idempotency_key),
    CHECK (request->>'fixture' IS NOT NULL AND request->>'fixture' = fixture),
    CHECK (status <> 'queued' OR attempt < 3),
    CHECK (status NOT IN ('running', 'completed', 'failed') OR attempt > 0),
    CHECK (
        (status = 'running' AND claim_token IS NOT NULL AND lease_until IS NOT NULL) OR
        (status <> 'running' AND claim_token IS NULL AND lease_until IS NULL)
    ),
    CHECK (
        (status = 'completed' AND verdict IS NOT NULL AND artifact_digest IS NOT NULL) OR
        (status <> 'completed' AND verdict IS NULL AND artifact_digest IS NULL)
    ),
    CHECK (
        (status = 'failed' AND error_code IS NOT NULL) OR
        (status <> 'failed' AND error_code IS NULL)
    ),
    CHECK (status <> 'cancelled' OR cancel_requested),
    CHECK (NOT cancel_requested OR status IN ('running', 'cancelled'))
);
CREATE INDEX jobs_ready ON projectx.jobs(created_at, id) WHERE status = 'queued';
CREATE INDEX jobs_expiring ON projectx.jobs(lease_until, id) WHERE status = 'running';
CREATE INDEX jobs_owner ON projectx.jobs(owner_id, created_at DESC, id DESC);
CREATE INDEX jobs_artifacts ON projectx.jobs(artifact_digest) WHERE artifact_digest IS NOT NULL;

-- One immutable attempt number and fencing identity per claim. The job row's
-- active claim must reference this exact attempt, not another job's token.
CREATE TABLE projectx.job_attempts (
    job_id uuid NOT NULL REFERENCES projectx.jobs(id),
    attempt_number smallint NOT NULL CHECK (attempt_number BETWEEN 1 AND 3),
    claim_token uuid NOT NULL UNIQUE,
    status text NOT NULL CHECK (status IN ('running', 'completed', 'failed', 'cancelled', 'interrupted')),
    started_at timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz,
    PRIMARY KEY (job_id, attempt_number),
    UNIQUE (job_id, attempt_number, claim_token),
    CHECK (
        (status = 'running' AND finished_at IS NULL) OR
        (status <> 'running' AND finished_at IS NOT NULL)
    )
);
CREATE UNIQUE INDEX job_attempts_one_running ON projectx.job_attempts(job_id) WHERE status = 'running';
ALTER TABLE projectx.jobs ADD CONSTRAINT active_attempt_claim
    FOREIGN KEY (id, attempt, claim_token)
    REFERENCES projectx.job_attempts(job_id, attempt_number, claim_token);

-- Global sequence (gaps allowed) preserves per-job cursor semantics when the
-- adapter serializes events and transitions under that job's row lock.
CREATE TABLE projectx.job_events (
    sequence bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    job_id uuid NOT NULL REFERENCES projectx.jobs(id),
    status text NOT NULL,
    kind text NOT NULL,
    attempt smallint NOT NULL CHECK (attempt BETWEEN 0 AND 3),
    occurred_at timestamptz NOT NULL DEFAULT now(),
    CHECK (
        (kind IN ('submitted', 'retry_queued') AND status = 'queued') OR
        (kind IN ('claimed', 'cancel_requested') AND status = 'running') OR
        (kind = 'completed' AND status = 'completed') OR
        (kind = 'failed' AND status = 'failed') OR
        (kind = 'cancelled' AND status = 'cancelled') OR
        (kind = 'interrupted' AND status IN ('failed', 'cancelled'))
    )
);
CREATE INDEX job_events_cursor ON projectx.job_events(job_id, sequence);

REVOKE ALL ON projectx.jobs, projectx.job_attempts, projectx.job_events FROM PUBLIC;
REVOKE ALL ON SEQUENCE projectx.job_events_sequence_seq FROM PUBLIC;
