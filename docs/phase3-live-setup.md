# Phase 3 live integration acceptance

The repository connection is separate from ProjectX's GitHub App. Nothing here requires sharing a private key, client secret, OAuth token or production database credential in chat. The exact user-controlled inputs are below. Do not deploy arbitrary execution.

## 1. Dedicated GitHub App

1. Open [GitHub App registration](https://github.com/settings/apps/new) on the owning account. Pick a unique name (for example ProjectX Investigation Dev), set the homepage to the project, restrict installation to **only this account**.
2. Enable repository permissions **Contents: read, Issues: read, Pull requests: read, Metadata: read** (metadata is automatic). Subscribe to Issues and Pull requests. Do not grant write or administration permissions. See [GitHub's official guide](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/registering-a-github-app).
3. Set webhook active only when an HTTPS ingress is available; the URL is `https://YOUR_HOST/api/github/webhook`. Set a separate random secret, SSL verification enabled, JSON content. Configure the same secret in the Next.js and FastAPI server environments.
4. Install the App only for the explicitly selected `keshav-const/ProjectX` repository (repository ID `1261334991`). Record the numeric App ID and installation ID (from the installation settings URL). Generate the PEM key, store securely, chmod 0600. Never put it in Git or a browser bundle.

For real source testing alone, the App registration needs the indicated read permissions, but the webhook can remain inactive until there is a hosted HTTPS endpoint. Event subscriptions are required for the actual webhook delivery gate, which remains explicitly unverified until then.

## 2. Run the real static acquisition check

With the private key file and the pinned service and Node dependencies on a trusted operator machine:

```sh
export PROJECTX_GITHUB_APP_ID=YOUR_APP_ID
export PROJECTX_GITHUB_APP_PRIVATE_KEY=/absolute/private/path/to/app.pem
python -m investigation_service.live_github_app \
  --repository keshav-const/ProjectX --repository-id 1261334991 \
  --installation-id YOUR_INSTALLATION_ID --commit "$(git rev-parse HEAD)"
```

Use a commit already published on the repository. The CLI validates App permission/installation identity, exact repository scope, real pinned Git objects and searchable static context; it revokes the installation token. It never writes to GitHub, runs fetched code or prints fetched source/credentials.

### Optional GitHub Actions path (no secret in chat)

Create an Actions environment named `phase3-live-app` under the repo's Settings → Environments. Restrict deployment to `projectx-v2` and use approval requirements if available. Configure the environment:

| Type | Name | Value |
| --- | --- | --- |
| Secret | `PROJECTX_GITHUB_APP_PEM` | Entire downloaded App private PEM (secure secret field only) |
| Variable | `PROJECTX_GITHUB_APP_ID` | Numeric App ID |
| Variable | `PROJECTX_INSTALLATION_ID` | Numeric installation ID |
| Optional variable | `PROJECTX_LIVE_WEBHOOK_URL` | Exact HTTPS ProjectX webhook URL |
| Optional variable | `PROJECTX_LIVE_DELIVERY_ID` | Numeric ID of a successful issue/PR webhook delivery |

Only after configuring the above, add a **repository-level Actions variable** `PROJECTX_PHASE3_LIVE_ENABLED=true` to opt in. Open [repository Actions variables](https://github.com/keshav-const/ProjectX/settings/variables/actions), choose **Variables → Repository variables → New repository variable**, and use the conventional value `true` without quotes (GitHub compares strings case-insensitively, so `TRUE` also satisfies this gate). An environment variable with this name is not available to the pre-job condition, and a secret of the same name does not satisfy the `vars` expression. If the live job is skipped before any steps, check this setting before regenerating a key. The live workflow is restricted to the V2 feature branch and the single approved repository. The key reaches only the final verification step as a private temporary file; the credential is revoked when acquisition finishes. The workflow can run on a matching feature-branch push. GitHub requires the workflow file to exist on the default branch for manual dispatch; because main is intentionally unchanged, use the local CLI or request the next meaningful feature-branch commit that touches the live workflow/source gate. Do not merge merely to trigger a test.

The owner-provisioned source check passed on [run 52744626190](https://github.com/keshav-const/ProjectX/actions/runs/52744626190). No further credential changes are required for the validated source-only configuration. For hosted acceptance, continue with the steps below.

## 3. Webhook ingress and real OAuth

For fresh V2 deployments follow the [PostgreSQL acceptance setup](phase3-hosted-setup.md) on an owner-controlled HTTPS host. Existing legacy installations can retain Auth.js and MongoDB. The FastAPI internal job API and trusted-fixture worker must remain private; see [service runbook](phase3-service.md). If using a local HTTPS development tunnel, expose only the public webhook route, not the job service or arbitrary code execution. Use a different OAuth App or existing known login OAuth App with callback `https://YOUR_HOST/api/auth/callback/github` (or the exact local development origin). The read-only GitHub App is distinct from the OAuth login app.

1. Sign in as the owning user. Read the application user ID from the authenticated `/api/auth/session` response; it must be the application DB user ID, not the GitHub actor ID.
2. In the FastAPI environment set `PROJECTX_GITHUB_GRANTS` to the approved installation/repository/owner mapping shown in the runbook, with the actual IDs and user ID. Restart API to load the mapping. Do not accept arbitrary user-provided mappings.
3. Create an approved issue or same-repository PR event (or redeliver a suitable real event via the App settings). Verify a GitHub delivery 202 and the corresponding entry in the authenticated Investigations inbox. No job should have been created automatically.
4. For a PR use `python -m investigation_service.index_repository --delivery GITHUB_DELIVERY_GUID --role head`, with the App credentials in the operator environment, same private service root, and configured grants. Open indexed context and verify that commit SHA, blob and line citations match the pinned PR revision. Check base as well.
5. Verify the real App's delivery API with the numeric delivery ID from its recent delivery details (not the delivery GUID). Add `--delivery-id NUMERIC_ID --webhook-url https://YOUR_HOST/api/github/webhook` to the live CLI, or set the optional Actions variables above. A successful real delivery check verifies the configured webhook URL, delivery installation and repository, event and ProjectX 202 acknowledgement. The authenticated inbox still needs visual verification; a 202 is not proof of index or persistence.
6. Run one Python and one TypeScript fixture via the signed-in UI, observe real transitions and digest-verified reports, cancel a queued job, and verify another account cannot view them. Sign out/relogin; verify the user ID remains stable and session JSON does not expose a provider token. Test removal/suspension on a disposable install only; tombstones deliberately persist.

Record the observed commit, workflow and delivery IDs, statuses and exact limitations in [Phase 3 validation](phase3-validation.md). Do **not** record keys, request payloads, private source, OAuth session cookies, access tokens or user database connection strings.

## Security and scope

The automated Chromium test seeds real encrypted Auth.js sessions with synthetic resolved IDs. It does not replace interactive GitHub OAuth consent, callback, actual provider identity persistence, live App registration or public ingress verification. The live App job checks the actual GitHub API; no external endpoint or credential is fabricated. Production distributed queues, private deployment, retention/backup, rate limits, attestation and independent isolation security acceptance remain separate.

### Interpreting the live check

The verifier reports fixed success stages for local key/configuration, App registration and installation, scoped pinned acquisition with credential revocation, and static index/context search. A failure identifies its stage and optionally a numeric GitHub HTTP status, never the credential or response body. A source-only pass explicitly keeps `webhook_delivery_verified` false until the separately provisioned HTTPS delivery gate runs.

The workflow checks both numeric environment variables before installing dependencies. Set the App ID from the App settings, not the installation ID or OAuth client ID. If the final step identifies a missing PEM, confirm that the secret is named `PROJECTX_GITHUB_APP_PEM` in the correct environment. The workflow prints only expected setting names, never their values. An existing live run can be retried from Actions after correcting owner settings, without a merge or dummy commit.

GitHub completed the rollout of longer stateless installation tokens in October 2026 ([provider announcement](https://blog.github.com/changelog/2026-10-02-stateless-github-app-installation-tokens-rolled-out/)). The source adapter accepts bounded opaque bearer strings, including periods, without trusting token claims. Validation uses the actual GitHub API permissions/repository scope and revokes the credential in a finally block. A source-policy rejection may append a fixed code such as `credential_format` or `repository_scope`; it never includes the raw credential, API response, or source.

### Recommended local development ingress

Keep Next.js on local port 3000 and the internal service on `127.0.0.1:8001`. On the owner machine, run `node infra/dev/webhook-relay.mjs` and point a temporary HTTPS tunnel at **only** `http://127.0.0.1:8787`. Never point the tunnel at port 3000 or 8001. The relay accepts only the exact signed webhook POST path; unrelated routes return 404, and the BFF and service retain HMAC and grant validation. Do not expose the worker. A temporary [Cloudflare Quick Tunnel](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/) is one option: `cloudflared tunnel --url http://127.0.0.1:8787`. A GitHub delivery cannot interact with an email/PIN gate; let HMAC protect this narrow endpoint. Use the printed HTTPS hostname plus `/api/github/webhook`. Stop the tunnel and disable/reset the App webhook after the test. This is a development path, not production ingress.

### Hosted alternative (no local RAM requirement)

For owner-operated remote acceptance, use the separate [hosted setup runbook](phase3-hosted-setup.md), which packages Next.js plus the private intake-only FastAPI in one container, requires fresh owner credentials, and explicitly prevents hosted execution.
