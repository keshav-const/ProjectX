# Phase 3 hosted acceptance — owner setup

This is an **owner-only read-only acceptance instance**, not the public production product. The goal is actual GitHub OAuth + MongoDB identity persistence, then signed GitHub App webhook delivery into its authorized inbox. The separately approved GitHub App static-acquisition workflow remains read-only. No worker or model review is enabled in this public development instance.

> **Sequencing update:** If starting with a fresh V2 database, pause before creating Atlas infrastructure. The [persistence roadmap](persistence-roadmap.md) recommends validating the PostgreSQL target first; this runbook is still valid for the existing MongoDB-compatible implementation. Do not substitute a PostgreSQL connection string into the current Mongo-specific container. A revised runbook will accompany a tested SQL-backed hosted profile.

## 1. Choose hosting (no local build required)

Use a single Docker web service running `Dockerfile.acceptance` from branch `projectx-v2`. Render or a comparable persistent container host can build this remotely; don't use Vercel/Netlify functions for the existing continuously running private API and local SQLite state. The image runs Next.js on the platform's public port and FastAPI on loopback port 8001. Never publish port 8001, expose a Docker socket, or start an execution worker. The platform terminates HTTPS.

### Render dashboard example

1. Create a new **Docker Web Service** from `keshav-const/ProjectX`, branch `projectx-v2`, root directory repository root, Dockerfile path `./Dockerfile.acceptance`. Keep one instance. No build/start command override is needed.
2. Choose the region close to the database; note the service's generated HTTPS hostname and outbound IP ranges (service → Connect → Outbound).
3. A free/ephemeral instance is only suitable for a short live test; a restart/redeploy may discard the SQLite inbox and artifacts. To keep state across deploys, a supported persistent volume must be mounted at `/var/lib/projectx` (Render requires a paid instance for persistent disks). Decide the plan yourself; no paid resource is provisioned by this repository.
4. Use `/investigations` as health-check path if the platform supports a path. Wait for required configuration before starting a successful deployment. If the hostname is only assigned after creation, create the empty service first and then set configuration; missing config fails closed.

References: [Render web services](https://render.com/docs/web-services), [persistent disks](https://render.com/docs/disks), [outbound IPs](https://render.com/docs/outbound-ip-addresses), [Vercel filesystem limitations](https://vercel.com/docs/functions/runtimes).

## 2. Fresh MongoDB development database

Reuse an existing Atlas cluster or create a development cluster in [MongoDB Atlas](https://cloud.mongodb.com/). Create one database user with **readWrite on `projectx_phase3_dev` only**; do not use the Atlas administrator as the application user. In Network Access, allow only the chosen hosting service's outbound IP ranges (not `0.0.0.0/0`). Obtain the driver connection URI under Connect → Drivers; use this database name, percent-encode special characters in the database username/password, and keep TLS enabled:

```
mongodb+srv://<dev-db-user>:<encoded-password>@<cluster-host>/projectx_phase3_dev?retryWrites=true&w=majority
```

The cookie signing secret is independent of the database password. The app creates its user document and unique GitHub ID index on a real first login. No V1 data migration, production credentials or new SQL database is required for this test. See [Atlas connections](https://www.mongodb.com/docs/atlas/connect-to-database-deployment/).

## 3. Separate GitHub OAuth login app

Open [New OAuth App](https://github.com/settings/applications/new). Use the actual generated hosting HTTPS hostname:

| Setting | Example |
| --- | --- |
| Application name | ProjectX Phase 3 Acceptance |
| Homepage URL | `https://YOUR_HOST` |
| Authorization callback URL | `https://YOUR_HOST/api/auth/callback/github` |
| Device flow | Disabled |

Copy its Client ID and generate a client secret into the **hosting service environment**. This is not App ID 6464230 and not installation ID 199373975; the existing read-only GitHub App remains unchanged. Use a fresh OAuth app, so its consent is only identity/email (`read:user user:email`), not repository permissions. See [GitHub OAuth registration](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/creating-an-oauth-app).

## 4. Hosting environment

Generate three different secrets (for example run `openssl rand -hex 32` three times, or use your host's generate-secret control). Configure values only via the hosting dashboard's private environment settings; do not paste them into chat, commits, public logs or browser JavaScript.

| Variable | Value |
| --- | --- |
| `AUTH_URL` | Public HTTPS origin, no trailing route |
| `AUTH_GITHUB_ID` | OAuth App Client ID |
| `AUTH_GITHUB_SECRET` | OAuth App Client Secret |
| `AUTH_SECRET` | Random signing secret (32+ bytes) |
| `MONGO_URI` | Secure URI for `projectx_phase3_dev` |
| `PROJECTX_SERVICE_SECRET` | Different random signing secret (32+ bytes) |
| `PROJECTX_GITHUB_WEBHOOK_SECRET` | Different random webhook secret (32+ bytes) |
| `PROJECTX_ACCEPTANCE_OWNER_GITHUB_ID` | `175597450` (verified connected keshav-const account ID) |
| `PROJECTX_GITHUB_GRANTS` | Initially `[]` |

The supervisor derives the local service URL, public web origin, private root and mandatory hosted/read-only modes. Do **not** configure OpenAI API keys or the GitHub App PEM on this app host. The preflight rejects non-HTTPS origins, missing or duplicate secrets, incorrect DB name, disabled TLS verification, or broad repository grants without printing values.

## 5. Real OAuth and identity persistence

1. Open `https://YOUR_HOST/api/auth/signin` and select GitHub. This uses the default identity-only scope. Do **not** choose the existing reviewer UI's public/private repository access choices in this acceptance instance; repository scopes are refused.
2. Complete the actual GitHub consent/login as the owner. The app must successfully upsert this immutable GitHub identity in MongoDB before it returns a usable session.
3. While signed in, visit `https://YOUR_HOST/api/acceptance/identity`. Expected 200 JSON: `{"persisted":true,"uniqueGithubIdentity":true,"ownerId":"YOUR_MONGO_OBJECT_ID"}`. Record the owner ID locally. This is an authorized read of the matching MongoDB record, exactly one identity and its unique index.
4. Sign out and sign back in. Repeat the identity check; the same `ownerId` must appear. No session token, OAuth access token, raw DB document or connection URI is required to share acceptance evidence.
5. Update the host's environment variable `PROJECTX_GITHUB_GRANTS` to this exact JSON with the returned owner ID (not the provider ID). Restart/redeploy the service with the same MongoDB database and secrets **before** trying the live webhook.

```json
[{"installation_id":199373975,"repository_id":1261334991,"repository":"keshav-const/ProjectX","owner":"YOUR_MONGO_OBJECT_ID"}]
```

The deployment must start and use the same internal user ID on the second login. This direct operator-reviewed binding is intentional; an untrusted webhook cannot assign itself an application owner.

## 6. Actual signed webhook

1. Open [GitHub App settings](https://github.com/settings/apps) → ProjectX Investigation Dev. Enable the webhook only after the host is ready.
2. Set URL to `https://YOUR_HOST/api/github/webhook`; set the exact same `PROJECTX_GITHUB_WEBHOOK_SECRET` as the host; leave SSL verification enabled. Subscribe to Issues and Pull requests. Keep the existing selected-repository installation and read permissions.
3. Generate one intentional test issue (opened or reopened) in ProjectX, or an approved same-repository PR event. GitHub's ping is not an inbox item. Check App → Advanced → Recent deliveries: the issue/PR must receive status 202 and the generic `{"detail":"Delivery received."}` acknowledgement.
4. While signed in, go to `/investigations` → Load inbox. Verify the event title/number and exactly one corresponding entry. Redeliver the same delivery and check deduplication. Job submission and model review must be refused in this deployment. If the host has a persistent mounted volume, restart the service and confirm the inbox item persists; if using an ephemeral host, do not claim restart durability.
5. In the GitHub repository environment `phase3-live-app`, add optional **variables** `PROJECTX_LIVE_WEBHOOK_URL` (exact HTTPS URL) and `PROJECTX_LIVE_DELIVERY_ID` (numeric GitHub delivery ID from Recent deliveries, not its GUID). Ask to rerun the existing live App workflow. It verifies the actual GitHub API webhook configuration and delivery acknowledgement. The inbox observation is a distinct persistence check; 202 alone does not prove it. No additional PEM is required.

If the host gets shut down after the test, disable the App webhook and remove the optional stale delivery variables. Retain the private database or volume only as authorized; do not remove the installation or delete data automatically.

## 7. Current status and limits

The GitHub App source-only workflow previously passed. The hosted image smoke uses synthetic signed events and credentials, not real GitHub or MongoDB. The owner must configure the named host, database, OAuth app and webhook; record actual results separately. Hosted execution remains expressly disabled. The full production migration, worker orchestration, quotas, attestation, rate limits, backup/restore and independent security review remain separate.
