-- Only the operator's fixed synthetic fixture planner can create a preview.
CREATE TABLE projectx.fixture_reviews (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id uuid NOT NULL REFERENCES projectx.users(id),
    fixture text NOT NULL CHECK (fixture IN ('payment-python','payment-typescript')),
    manifest jsonb NOT NULL CHECK (jsonb_typeof(manifest)='object' AND octet_length(manifest::text)<=65536),
    manifest_digest text NOT NULL CHECK (manifest_digest ~ '^[0-9a-f]{64}$'),
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL DEFAULT now()+interval '24 hours',
    CHECK (expires_at > created_at),
    UNIQUE(id,owner_id,manifest_digest)
);
CREATE INDEX fixture_reviews_owner ON projectx.fixture_reviews(owner_id,created_at DESC);
CREATE TABLE projectx.fixture_decisions (
    review_id uuid PRIMARY KEY,
    owner_id uuid NOT NULL,
    manifest_digest text NOT NULL,
    decision text NOT NULL CHECK (decision IN ('approve','reject')),
    decided_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    FOREIGN KEY(review_id,owner_id,manifest_digest)
      REFERENCES projectx.fixture_reviews(id,owner_id,manifest_digest),
    UNIQUE(review_id,decision)
);
CREATE TABLE projectx.fixture_redemptions (
    review_id uuid PRIMARY KEY,
    decision text NOT NULL DEFAULT 'approve' CHECK (decision='approve'),
    consumed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    FOREIGN KEY(review_id,decision) REFERENCES projectx.fixture_decisions(review_id,decision)
);
REVOKE ALL ON projectx.fixture_reviews,projectx.fixture_decisions,projectx.fixture_redemptions FROM PUBLIC;
