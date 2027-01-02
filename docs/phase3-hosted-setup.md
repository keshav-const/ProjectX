# ProjectX owner-only GitHub acceptance

Use PostgreSQL for a fresh V2 deployment. This image exposes identity and signed event intake with execution disabled. The previous MongoDB/SQLite profile remains available for legacy compatibility. Keep the environments and signing secrets separate.

## 1. Choose hosting (no local build required)

Use a single Docker web service running `Dockerfile.acceptance` from branch `projectx-v2`. Render or a comparable persistent container host can build this remotely; don't use Vercel/Netlify functions for the existing continuously running private API and supervisor. The image runs Next.js on the platform's public port and FastAPI on loopback port 8001. Never publish port 8001, expose a Docker socket, or start an execution worker. The platform terminates HTTPS.

### Render dashboard example

1. Create a new **Docker Web Service** from `keshav-const/ProjectX`, branch `projectx-v2`, root directory repository root, Dockerfile path `./Dockerfile.acceptance`. Keep one instance. No build/start command override is needed.
2. Choose the region close to the database; note the service's generated HTTPS hostname and outbound IP ranges (service → Connect → Outbound).
3. A free/ephemeral instance is only suitable for a short live test; a restart/redeploy may discard local artifacts but the remote SQL inbox survives. To keep state across deploys, a supported persistent volume must be mounted at `/var/lib/projectx` (Render requires a paid instance for persistent disks). Decide the plan yourself; no paid resource is provisioned by this repository.
4. Use `/investigations` as health-check path if the platform supports a path. Wait for required configuration before starting a successful deployment. If the hostname is only assigned after creation, create the empty service first and then set configuration; missing config fails closed.

References: [Render web services](https://render.com/docs/web-services), [persistent disks](https://render.com/docs/disks), [outbound IPs](https://render.com/docs/outbound-ip-addresses), [Vercel filesystem limitations](https://vercel.com/docs/functions/runtimes).

## 2. Development PostgreSQL database

The shared Supabase database is already migrated. [Activate the two service accounts privately](postgresql-development.md#activate-only-when-the-hosting-environment-is-ready). The image includes the verified Supabase root for the Session pooler. Use px_web and px_intake with the same project suffix and explicit port 5432.

Use an isolated Supabase development project or compatible PostgreSQL 16+ database. Follow the [migration and runtime role instructions](postgresql-development.md#restricted-runtime-identities). Supply two distinct login users with distinct passwords on the same host, port and database, one inheriting projectx_identity and one inheriting projectx_intake. Use direct or session connections with a certificate chain trusted by the image. Both URLs must end in `?sslmode=verify-full`. Percent-encode credentials. If the CA is private, install its trusted root in both runtimes before deployment. Keep certificate verification enabled. The container does not run migrations. No worker, indexer, AI secret, migration or MongoDB credential belongs in this profile.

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
| `PROJECTX_PERSISTENCE` | `postgres` |
| `PROJECTX_IDENTITY_DATABASE_URL` | Restricted identity login |
| `PROJECTX_INTAKE_DATABASE_URL` | Restricted inbox login |
| `PROJECTX_SERVICE_SECRET` | Different random signing secret (32+ bytes) |
| `PROJECTX_GITHUB_WEBHOOK_SECRET` | Different random webhook secret (32+ bytes) |
| `PROJECTX_ACCEPTANCE_OWNER_GITHUB_ID` | `175597450` (verified connected keshav-const account ID) |
| `PROJECTX_GITHUB_GRANTS` | Initially `[]` |

The supervisor derives the local service URL, public web origin, private root and mandatory hosted/read-only modes. Do **not** configure OpenAI API keys or the GitHub App PEM on this app host. The preflight rejects non-HTTPS origins, missing or duplicate secrets, mismatched database targets, disabled TLS verification, or broad repository grants without printing values.

## 5. Real OAuth and identity persistence

1. Open `https://YOUR_HOST/api/auth/signin` and select GitHub. This uses the default identity-only scope. Do **not** choose the existing reviewer UI's public/private repository access choices in this acceptance instance; repository scopes are refused.
2. Complete the actual GitHub consent/login as the owner. The app must successfully upsert this immutable GitHub identity in PostgreSQL before it returns a usable session.
3. While signed in, visit `https://YOUR_HOST/api/acceptance/identity`. Expected 200 JSON: `{"persisted":true,"uniqueGithubIdentity":true,"ownerId":"YOUR_OWNER_UUID"}`. Record the owner ID locally. This is an authorized read of the matching PostgreSQL record, exactly one identity and its unique index.
4. Sign out and sign back in. Repeat the identity check; the same `ownerId` must appear. No session token, OAuth access token, raw DB document or connection URI is required to share acceptance evidence.
5. As the operator, create the matching database grant after checking that the returned UUID matches the approved GitHub account. Run in one transaction. Replace the placeholder. A conflicting binding must be investigated before proceeding.

```sql
BEGIN;
INSERT INTO projectx.repositories(github_repository_id,full_name)
VALUES (1261334991,'keshav-const/ProjectX') ON CONFLICT DO NOTHING;
INSERT INTO projectx.installation_grants(installation_id,repository_id,owner_id)
SELECT 199373975,r.github_repository_id,u.id
FROM projectx.users u CROSS JOIN projectx.repositories r
WHERE u.id='YOUR_OWNER_UUID'::uuid AND u.github_id=175597450
  AND r.github_repository_id=1261334991 AND r.full_name='keshav-const/ProjectX';
-- Expect one insertion. Roll back and investigate if zero rows matched.
COMMIT;
```

6. Update the host's environment variable `PROJECTX_GITHUB_GRANTS` to this exact JSON with the returned owner ID (not the provider ID). Restart/redeploy the service with the same PostgreSQL database and secrets **before** trying the live webhook.

```json
[{"installation_id":199373975,"repository_id":1261334991,"repository":"keshav-const/ProjectX","owner":"YOUR_OWNER_UUID"}]
```

The deployment must start and use the same internal user ID on the second login. This direct operator-reviewed binding is intentional; an untrusted webhook cannot assign itself an application owner.

## 6. Actual signed webhook

1. Open [GitHub App settings](https://github.com/settings/apps) → ProjectX Investigation Dev. Enable the webhook only after the host is ready.
2. Set URL to `https://YOUR_HOST/api/github/webhook`; set the exact same `PROJECTX_GITHUB_WEBHOOK_SECRET` as the host; leave SSL verification enabled. Subscribe to Issues and Pull requests. Keep the existing selected-repository installation and read permissions.
3. Generate one intentional test issue (opened or reopened) in ProjectX, or an approved same-repository PR event. GitHub's ping is not an inbox item. Check App → Advanced → Recent deliveries: the issue/PR must receive status 202 and the generic `{"detail":"Delivery received."}` acknowledgement.
4. While signed in, go to `/investigations` → Load inbox. Verify the event title/number and exactly one corresponding entry. Redeliver the same delivery and check deduplication. Job submission and model review must be refused in this deployment. Restart the service and confirm the owner and inbox entry persist in the same SQL database.
5. In the GitHub repository environment `phase3-live-app`, add optional **variables** `PROJECTX_LIVE_WEBHOOK_URL` (exact HTTPS URL) and `PROJECTX_LIVE_DELIVERY_ID` (numeric GitHub delivery ID from Recent deliveries, not its GUID). Ask to rerun the existing live App workflow. It verifies the actual GitHub API webhook configuration and delivery acknowledgement. The inbox observation is a distinct persistence check; 202 alone does not prove it. No additional PEM is required.

If the host gets shut down after the test, disable the App webhook and remove the optional stale delivery variables. Retain the private database or volume only as authorized; do not remove the installation or delete data automatically.

## 7. Current status and limits

The GitHub App source-only workflow previously passed. The image smoke covers the legacy profile. The production-build SQL HTTP test uses restricted PostgreSQL logins, seeded Auth.js cookies and synthetic signed events. It does not exercise live GitHub consent or actual external delivery. The owner must configure the named host, database, OAuth app and webhook; record actual results separately. Hosted execution remains expressly disabled. The full production migration, worker orchestration, quotas, attestation, rate limits, backup/restore and independent security review remain separate.
