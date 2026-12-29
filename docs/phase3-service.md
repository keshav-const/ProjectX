# Phase 3 investigation service

Phase 3 introduces an authenticated **internal** service and trusted-fixture worker without changing the existing reviewer. The implementation is incremental, with SQLite for single-host development and strict job contracts. Arbitrary repository/witness execution is not exposed.

## State and queue

A job is queued, running, completed, failed or cancelled. A completed job has a separate evidence verdict (reproduced, not_reproduced, inconclusive). SQLite WAL transactions serialize claims, enforce owner/idempotency uniqueness and persist transition events atomically. Attempt-specific random claim tokens fence stale completion; failed jobs may be retried up to three attempts. An interrupted worker fails its running attempts rather than automatically replaying external effects. This is not a distributed queue.

Only the fixed payment-python and payment-typescript synthetic fixtures are accepted. No user-selected filesystem paths, shell commands, source code or dependency installs enter the execution contract.

## Internal API

Set a high-entropy PROJECTX_SERVICE_SECRET (minimum 32 bytes) and optionally PROJECTX_SERVICE_ROOT (private directory, default .projectx/service). Run:

```sh
python -m pip install -r requirements-service.txt
python -m uvicorn investigation_service.api:app_from_env --factory --host 127.0.0.1 --port 8001
```

The web server will mint short-lived audience-bound service assertions after authenticating its user. Requests use Authorization: Bearer (assertion) and job creation requires Idempotency-Key. Endpoints: GET /health, POST/GET /v1/jobs, GET /v1/jobs/{id}, GET /v1/jobs/{id}/events?after=0, POST /v1/jobs/{id}/cancel and /retry. Wrong-owner jobs are indistinguishable from missing jobs. Do not directly expose the service on the Internet.

## Worker and evidence

In a separate terminal with the same PROJECTX_SERVICE_ROOT and Python/Node runtimes:

```sh
python -m investigation_service.worker
# Or claim at most one queued job:
python -m investigation_service.worker --once
```

The API never runs code. The worker initially executes only two original, trusted built-in synthetic fixtures on the local host. It holds an exclusive worker lease, marks interrupted jobs failed/cancelled, passes cancellation to the existing engine, and publishes completed results only after atomically storing bounded JSON evidence under SHA-256. GET /v1/jobs/{id}/artifact is owner-scoped and rechecks the digest. Integrity is not attestation; unpublished orphan files and retention are future operational work. The worker emits metadata-only structured fields in logs.

## GitHub App intake (disabled by default)

Configure a separate high-entropy PROJECTX_GITHUB_WEBHOOK_SECRET and operator-approved PROJECTX_GITHUB_GRANTS JSON array, e.g. [{"installation_id":12,"repository_id":34,"repository":"owner/repo","owner":"internal-user-id"}]. The owner is the application user ID, never the webhook actor. POST /v1/github/webhook validates the raw signed delivery, accepts issue/PR opened or reopened and same-repo PR synchronize events, and deduplicates delivery/body. GET /v1/github/inbox returns the authenticated owner's metadata. No webhook schedules execution. Live installation and delivery are not configured in this development environment.

The read-only GitHubSource adapter obtains a repository-scoped installation token from an operator-held GitHub App private key and acquires only exact commit/tree/blob objects. It validates Git blob content identity and hard-caps selected source files/bytes. No clone, checkout or execution. Live App provisioning is not part of the current local synthetic tests.

## Static repository intelligence

Native Python AST and the installed TypeScript compiler parser produce bounded symbols and line ranges, imports, syntactic calls, approximate local import edges, test labels and parse-error/truncation metadata. No repository code is imported or executed. Lexical search retrieves bounded excerpts with immutable blob IDs. This is selective syntax-only retrieval, not a full semantic call graph or embedding-based RAG.

### Index a received same-repository PR

Set PROJECTX_GITHUB_APP_ID and PROJECTX_GITHUB_APP_PRIVATE_KEY to the App ID/client ID and private-key file path in the operator indexing environment (never commit the key). The configured App needs repository contents read and issue/PR event subscriptions. With a recorded delivery:

```sh
python -m investigation_service.index_repository --delivery DELIVERY_ID --role head
```

The CLI rechecks the grant, acquires the exact recorded SHA and persists the bounded static index. GET /v1/github/inbox/{delivery}/context?role=head&q=payment returns owner-scoped excerpts and coverage metadata. Changed grants block access. This requires actual GitHub App setup and outbound GitHub API access, which have not yet been live-tested.

GET /v1/jobs/{id}/stream delivers persisted transition events with sequence IDs, heartbeats and a terminal event. Streams are bounded in duration; use Last-Event-ID or after for replay.

## Next.js service bridge

Set server-only PROJECTX_SERVICE_URL (e.g. http://127.0.0.1:8001) and the identical PROJECTX_SERVICE_SECRET in Next.js, along with existing Auth.js settings. If behind a reverse proxy, set PROJECTX_WEB_ORIGIN to the exact trusted web origin for mutation checks. Never prefix these secrets with NEXT_PUBLIC_. The BFF uses the session's internal user ID for a short-lived service assertion and maps fixed job, event, artifact and inbox/context calls; no generic proxy or browser service token.

On /investigations, sign in through the existing GitHub login to submit approved fixtures, select a job, inspect persisted transition history, cancel/retry and open evidence. The browser verifies evidence SHA-256 and report consistency. The GitHub context panel loads the owner's webhook inbox and searches indexed base/head revisions. Local JSON import remains available without the service.

## Optional isolated fixture worker

On the previously validated dedicated Linux worker, set PROJECTX_SERVICE_SANDBOX_IMAGE_ID to an operator-provisioned immutable local image ID. PROJECTX_SERVICE_SANDBOX_STATE_DIR optionally selects the shared persistent Phase 2 journal (default ~/.projectx/runsc-worker); all controllers on the daemon must use the same directory. The worker preflights before claiming a job and stops on isolation errors without falling back. The service still accepts only compiled-in fixtures.

For metadata-only request logging, start uvicorn with --no-access-log and configure the investigation_service logger at INFO; request IDs are returned to clients. Default uvicorn access logs can contain search terms, so disable those for private source indexing. Full distributed tracing is not yet implemented.

## Local full-stack setup and next integration check

From the repository root install Node dependencies with `npm ci`, create a Python virtual environment (`python -m venv .venv`, activate it) and install the pinned service requirements. Use an absolute, private service root shared by both Python processes, and a strong independent service secret.

```sh
# Generate once locally and retain only in secure environment configuration.
python -c 'import secrets; print(secrets.token_urlsafe(48))'
# API (same secret/root as configured in the service environment)
python -m uvicorn investigation_service.api:app_from_env --factory --host 127.0.0.1 --port 8001 --no-access-log
# Separate terminal, same virtual environment and service root
python -m investigation_service.worker
# Separate terminal, existing Auth.js/MongoDB config and service URL/secret
npm run dev
```

Set `PROJECTX_SERVICE_ROOT`, `PROJECTX_SERVICE_SECRET` in the API environment and use the same root for the worker. Set `PROJECTX_SERVICE_URL=http://127.0.0.1:8001` and the same secret in the Next.js server environment, alongside the existing `AUTH_SECRET`, `AUTH_GITHUB_ID`, `AUTH_GITHUB_SECRET` and `MONGO_URI`. See the README for OAuth callback setup. Open /investigations after signing in. Keep secrets outside source control, browser bundles and logs. Do not paste real credentials into chat or issue comments.

For the live GitHub integration, create a dedicated GitHub App separate from the login OAuth App; enable read-only contents, metadata, issues and pull-request access with the relevant event subscriptions. Install on an explicit test repository, map its numeric installation and repository IDs to the authenticated internal application user ID, and configure the webhook secret. Supply the App ID and private key **file path** only in the operator indexing environment. A secure HTTPS webhook ingress to just the signature-verified webhook route is needed; keep the job API private. Test wrong-owner, changed grants, signature failures and pinned revision retrieval before wider use. Use the operator command above to build base/head context; do not run repository code.

The actual dedicated CI pipeline exercised both queued synthetic fixtures through gVisor; see [validation evidence and remaining gates](phase3-validation.md). Live App installation and authenticated full-stack browser testing have not been performed.

### OAuth credential boundary

The browser-visible session no longer contains the GitHub OAuth access token. Legacy review routes read the encrypted Auth.js cookie server-side and require the resolved application user ID to match before making GitHub requests. Missing provider credentials require reauthentication; no global PAT is substituted for a user's authorization decision. The investigation bridge still uses only the application user ID.

### Public webhook path

Configure GitHub App webhook URL as `https://<your-projectx-host>/api/github/webhook`. Set the **same** independent high-entropy `PROJECTX_GITHUB_WEBHOOK_SECRET` in the Next.js server and FastAPI environments. Keep the internal API behind private network/TLS; public Next.js ingress authenticates the exact signed raw bytes, forwards only the fixed webhook route and never forwards cookies or OAuth headers. HTTPS, JSON payloads, GitHub delivery signatures and the 256 KiB body limit are required. Enable deployment-level rate limiting and request timeouts. See [GitHub's registration guide](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/registering-a-github-app).

### Installation lifecycle

Subscribe to issues and pull requests; GitHub Apps also deliver installation and installation-repository lifecycle events. Signed delete, suspend and repository removal events persist fail-closed tombstones. Old inbox/context becomes inaccessible and further intake/indexing is blocked, even after restart with unchanged grants. Adding repositories or unsuspending does not automatically restore access. Use explicit operator review and a fresh installation identity for this prototype; do not clear tombstones manually. Missed delivery reconciliation and source data deletion are separate retention concerns.

The acquisition adapter independently checks that the minted credential lists exactly the approved repository and contains only contents/metadata read permissions, then revokes it immediately on both success and failure. The operator PEM file must be owned by the process user, mode 0600 (or stricter), and a regular non-symlink file. GitHub App credentials are never required by the API, BFF or execution worker.

### Authenticated regression test

From the repo root, with Python service dependencies installed and `npm ci` complete:

```sh
npm run build
node tests/e2e/phase3.mjs --http-only
# Optional browser run on a dedicated test environment with Playwright 1.62.1:
npm install --no-save --package-lock=false --ignore-scripts playwright@1.62.1
npx --no-install playwright install chromium
node tests/e2e/phase3.mjs
```

The harness uses fresh random secrets, two genuine Auth.js JWE cookies for synthetic identities, separate API/worker processes, and temporary private state. It does not modify OAuth configuration, use real App credentials, execute fetched source or add a login bypass. The authenticated HTTP suite verifies the actual session and service path. The dedicated workflow exercises the production-build UI in Chromium. Interactive GitHub OAuth, actual App installation and live public webhook delivery remain separate acceptance checks.

### Offline retention

For single-host development, stop the API, worker, and indexing processes and take an operator-controlled private backup before applying retention:

```sh
python -m investigation_service.retention --days 30
# Review counts; only after confirming quiescence and the exact private root:
python -m investigation_service.retention --days 30 --apply --confirm-quiesced
```

Dry-run is the default. The command deletes old or revoked GitHub inbox/index references and unreferenced eligible artifacts, preserves job evidence and all revocation tombstones, and prints only counts. It does not delete existing jobs, erase backups or provide secure-wipe guarantees. Non-revoked webhook delivery IDs age out with their inbox record; old redelivery can recreate metadata, so do not use this as a complete production replay/retention policy.

The dashboard clears prior context on inbox refresh and discards outdated in-flight search results. Service-stored evidence is shown only for the current authenticated owner; explicitly imported local reports remain independent. The backend remains the authorization boundary.
