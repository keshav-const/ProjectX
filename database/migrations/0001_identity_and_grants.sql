-- Plain PostgreSQL 16+, no extensions or provider-specific roles.
-- Schema is created transactionally by database.migrate.
CREATE TABLE projectx.users (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    github_id bigint NOT NULL UNIQUE CHECK (github_id BETWEEN 1 AND 9007199254740991),
    legacy_mongo_id text UNIQUE CHECK (legacy_mongo_id ~ '^[a-f0-9]{24}$'),
    login text,
    name text,
    email text,
    avatar_url text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

-- Canonical provider identity, independent of mutable owner/name.
CREATE TABLE projectx.repositories (
    github_repository_id bigint PRIMARY KEY CHECK (github_repository_id > 0),
    full_name text NOT NULL CHECK (full_name ~ '^[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}$'),
    created_at timestamptz NOT NULL DEFAULT now()
);

-- One explicitly approved owner for an installation/repository pair.
-- The composite unique key allows downstream delivery/context rows to
-- reference the exact owner AND the approved installation/repository pair.
CREATE TABLE projectx.installation_grants (
    installation_id bigint NOT NULL CHECK (installation_id > 0),
    repository_id bigint NOT NULL REFERENCES projectx.repositories(github_repository_id),
    owner_id uuid NOT NULL REFERENCES projectx.users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (installation_id, repository_id),
    UNIQUE (installation_id, repository_id, owner_id)
);
CREATE INDEX installation_grants_owner ON projectx.installation_grants(owner_id, repository_id);

REVOKE ALL ON projectx.users, projectx.repositories, projectx.installation_grants FROM PUBLIC;
