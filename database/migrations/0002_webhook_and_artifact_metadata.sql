-- Signed delivery metadata; only the existing verified webhook adapter may
-- populate these rows after signature, scope and monotonic revocation checks.
CREATE TABLE projectx.webhook_deliveries (
    delivery_id text PRIMARY KEY CHECK (delivery_id ~ '^[A-Za-z0-9_-]{1,128}$'),
    body_sha256 text NOT NULL UNIQUE CHECK (body_sha256 ~ '^[a-f0-9]{64}$'),
    installation_id bigint NOT NULL,
    repository_id bigint NOT NULL,
    owner_id uuid NOT NULL,
    repository_name text NOT NULL CHECK (repository_name ~ '^[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}$'),
    kind text NOT NULL CHECK (kind IN ('issues', 'pull_request')),
    item_number bigint NOT NULL CHECK (item_number > 0),
    action text NOT NULL,
    title text NOT NULL CHECK (char_length(title) <= 200),
    base_sha text,
    head_sha text,
    received_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (installation_id, repository_id, owner_id)
        REFERENCES projectx.installation_grants(installation_id, repository_id, owner_id),
    CHECK (
        (kind = 'issues' AND action IN ('opened', 'reopened') AND
         base_sha IS NULL AND head_sha IS NULL) OR
        (kind = 'pull_request' AND action IN ('opened', 'reopened', 'synchronize') AND
         base_sha IS NOT NULL AND head_sha IS NOT NULL AND
         base_sha ~ '^[a-f0-9]{40}$' AND head_sha ~ '^[a-f0-9]{40}$')
    ),
    UNIQUE (delivery_id, owner_id, base_sha, head_sha)
);
CREATE INDEX webhook_deliveries_owner ON projectx.webhook_deliveries(owner_id, received_at DESC, delivery_id);

-- Independent monotonic tombstones. Intentionally not foreign-keyed to active
-- grants: revocation history must survive removal of an approved grant.
-- Runtime roles must later have insert/read only, never unrestricted deletion.
CREATE TABLE projectx.github_installation_revocations (
    installation_id bigint PRIMARY KEY CHECK (installation_id > 0),
    reason text NOT NULL CHECK (reason IN ('deleted', 'suspend')),
    received_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE projectx.github_repository_revocations (
    installation_id bigint NOT NULL CHECK (installation_id > 0),
    repository_id bigint NOT NULL CHECK (repository_id > 0),
    reason text NOT NULL CHECK (reason = 'removed'),
    received_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (installation_id, repository_id)
);

-- Content-addressed metadata, not artifact bytes or proof of provenance. The
-- object key is derived from the digest by the private storage adapter.
-- A digest never authorizes a read. Scope reads through job/index references.
CREATE TABLE projectx.artifacts (
    digest text PRIMARY KEY CHECK (digest ~ '^[a-f0-9]{64}$'),
    byte_count integer NOT NULL CHECK (byte_count BETWEEN 1 AND 2097152),
    created_at timestamptz NOT NULL DEFAULT now()
);

-- The duplicated immutable base/head pair makes the exact revision foreign-key
-- check possible. Generated commit_sha cannot disagree with the selected role.
-- Non-null base/head means issue-only deliveries cannot be indexed as PRs.
CREATE TABLE projectx.repo_indexes (
    delivery_id text NOT NULL,
    owner_id uuid NOT NULL,
    revision_role text NOT NULL CHECK (revision_role IN ('base', 'head')),
    base_sha text NOT NULL,
    head_sha text NOT NULL,
    commit_sha text GENERATED ALWAYS AS (
        CASE revision_role WHEN 'base' THEN base_sha ELSE head_sha END
    ) STORED,
    artifact_digest text NOT NULL REFERENCES projectx.artifacts(digest),
    indexed_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (delivery_id, revision_role),
    FOREIGN KEY (delivery_id, owner_id, base_sha, head_sha)
        REFERENCES projectx.webhook_deliveries(delivery_id, owner_id, base_sha, head_sha)
);
CREATE INDEX repo_indexes_owner ON projectx.repo_indexes(owner_id, delivery_id);
CREATE INDEX repo_indexes_artifact ON projectx.repo_indexes(artifact_digest);

REVOKE ALL ON projectx.webhook_deliveries, projectx.github_installation_revocations,
    projectx.github_repository_revocations, projectx.artifacts, projectx.repo_indexes FROM PUBLIC;
