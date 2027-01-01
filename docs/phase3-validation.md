# Phase 3 validation checkpoint

Date: 2026-12-29. Branch: `projectx-v2`. This checkpoint covers the controlled, single-host investigation-service prototype. It is not a deployment or security approval for untrusted workloads.

## Observed validation

| Check | Result |
| --- | --- |
| Existing Python investigator discovery | 67 tests discovered: 56 passed, 11 dedicated live tests intentionally skipped locally |
| Investigation service discovery after final consistency fixes | 22 tests discovered: 21 passed, 1 opt-in live test intentionally skipped locally |
| Node report, review scoring and service bridge tests | 18 passed |
| TypeScript typecheck and focused ESLint | Passed; existing unrelated lint debt not asserted clean |
| Next.js production build | Passed, 12 static pages generated |
| Separate local API and worker processes | Both approved fixture jobs completed; persisted evidence digests and terminal SSE observed; unauthenticated API rejected (401) |
| Built Next.js HTTP smoke | Investigation page returned 200; unauthenticated BFF returned 401. No authenticated browser/OAuth session exercised |
| Dedicated Linux sandbox probes and queued isolated-service integration | [GitHub Actions run 52372191600](https://github.com/keshav-const/ProjectX/actions/runs/52372191600): all 11 live Phase 2 probes passed in 15.308s; Phase 3 integration passed in 5.617s and executed **both** queued Python and TypeScript fixtures with the experimental runsc transport |
| Runtime image ID of observed successful run | `sha256:7ef8fd2d2c6c8a8db661f95b971b5e2f694191561908004f486a83b58ee02091` |
| Measured host controls and cleanup | One CPU, 512 MiB memory, swap 0, PID cap 64; final labeled container inventory empty |

After the final consistency fixes, [GitHub Actions run 52372679517](https://github.com/keshav-const/ProjectX/actions/runs/52372679517) also succeeded: 11 actual sandbox probes passed in 14.347s, the two-runtime isolated service integration passed in 5.590s, all host limit checks were repeated, and the final container inventory was empty. The recorded image was `sha256:800721d8866152bed54676a16de91c09edf9ca262543ed72727f9d5079dc1d75`. This is the latest observed code-validation run before the documentation-only checkpoint.

The real isolated-service test validates queue-to-worker-to-report-to-artifact, not arbitrary source execution. Reports still label the isolated transport experimental/unverified. The image ID verifies the local image used in that run, not a signed release attestation. The later final consistency fix separately exercises actual ephemeral RSA signing, durable artifact digest validation, true citation end-line bounds and no-fallback policy refusal. GitHub App acquisition was tested with simulated HTTP responses; no real installation or credentials were used.

## Reproduce locally

From the repository root (see [service runbook](phase3-service.md) for environment configuration):

```sh
npm ci
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-service.txt
python -m unittest discover -s investigator/tests -v
python -m unittest discover -s investigation_service/tests -v
npm test
npm run typecheck
npm run build
```

Live tests deliberately require separately provisioned dedicated Linux Docker/runsc infrastructure and are not enabled by the ordinary discovery commands. See [the workflow](../.github/workflows/runsc-validation.yml) for the actual disposable validation sequence. Test output may contain a Node module-type warning and a Starlette test-client deprecation warning; neither was a failing test. Do not enable live checks on the application host.

## Incremental implementation history

Every slice was committed and published individually as the repository owner, with accompanying tests and decision records.

| Commit | Implementation | Decision |
| --- | --- | --- |
| `5ab4a34` | Durable owner-scoped job/event queue | ADR-025 |
| `f16a727` | Authenticated internal FastAPI | ADR-026 |
| `c9a523d` | Leased worker and content-addressed evidence | ADR-027 |
| `aae17ef` | Signed, grant-checked GitHub webhook inbox | ADR-028 |
| `aca4ef3` | Read-only pinned GitHub App acquisition | ADR-029 |
| `3eef2e2` | Native syntax index and bounded retrieval | ADR-030 |
| `554a5a1` | Operator index publication and SSE replay | ADR-031 |
| `c34568d` | Narrow authenticated Next.js BFF | ADR-032 |
| `cc9bd50` | Integrated dashboard and static context browser | ADR-033 |
| `e362fed` | Isolated worker integration and live probes | ADR-034 |
| `17f067f` | Evidence, citations and no-fallback consistency | ADR-035 |

The [decision log](../decision.md) explains why each was selected, alternatives, consequences and validation. The main branch is not part of this implementation.

## Remaining operational acceptance gates

1. Provision a real GitHub App with read-only repository contents, metadata and issue/PR permissions, install on an explicitly authorized test repository, configure securely managed secrets and verified owner grants, and test signed public webhook ingress, revocation, pinned source acquisition and authorization failures. Keep webhook intake separate from execution.
2. Configure the existing Auth.js login and MongoDB, start the internal service and worker, and perform a real authenticated browser flow for submissions, status replay, evidence, cancellation/retry and indexed context. Address preexisting OAuth access-token exposure before hosting.
3. Choose production queue/state infrastructure, backup/restore, source/artifact retention, service secret rotation, quotas and observability. SQLite and its worker lease are single-host only; no distributed tracing or multi-tenant scheduling is established.
4. Independently review isolation, parser and credential boundaries; verify release provenance and artifact attestation. Public/user-generated code execution remains forbidden.
5. Only then expand toward Phase 4 AI-led investigation with explicit budgets, hypotheses, cited context, proposed witnesses, approval and evaluation. No automatic witness generation or execution in Phase 3.

A completed job is not necessarily a reproduced bug; its evidence verdict remains independent of the operational lifecycle. A content hash is integrity evidence, not a proof of trustworthy execution. The original reviewer and local evidence import remain intact.

## Continuation — authenticated integration hardening (2026-12-30)

The following changes extend the controlled prototype; the prior checkpoint remains historical evidence. They do not claim actual GitHub App credentials were configured or that the product was hosted.

| Published commit | Implementation | Decision |
| --- | --- | --- |
| `a5893d8` | Browser session OAuth credential redaction and server-side matched cookie retrieval | ADR-037 |
| `d8095cb` | Bounded signed public webhook ingress | ADR-038 |
| `10dc081` | Durable installation/repository revocation tombstones | ADR-039 |
| `a6cf3d6` | Independent installation repository scope verification and post-acquisition token revocation | ADR-040 |
| `afbe51b` | Production-build authenticated HTTP/Chromium integration harness | ADR-041 |
| `3fbb5fa` | Owner-provisioned live App acceptance CLI, CI gate and setup runbook | ADR-042 |
| `6c1de51` | Offline source retention and reference-safe artifact maintenance | ADR-043 |
| `f16cfa4` | Clear stale context after refresh and bind display to current authenticated owner | ADR-044 |
| `89b12b7` | Separate live static acquisition from HTTPS webhook delivery acceptance | ADR-045 |
| `38f82e4` | Explicit accessible fixture selector name following real Chromium failure | ADR-046 |

### Observed regression and integration evidence

- Local service discovery: 30 discovered, 29 passed, one dedicated live test intentionally skipped.
- Local investigator discovery: 67 discovered, 56 passed, 11 dedicated live tests intentionally skipped. Node tests: 22 passed. TypeScript typecheck and focused lint passed; unrelated legacy lint debt not asserted clean.
- Next.js production build passed. Actual separate production Next.js, FastAPI and worker processes passed the authenticated HTTP integration twice, using real encrypted Auth.js JWE sessions for two synthetic identities. Confirmed OAuth-token omission from browser session JSON; no, expired, tampered and bearer-only session refusal; cross-origin/extra-field refusal; wrong-owner refusal; cancel, interrupted-attempt recovery, retry, both fixture runtime reports, exact SHA-256 evidence and SSE cursor replay; signed byte-preserving Next.js webhook ingress, replay/deduplication, owner-scoped static context, and signed suspension revocation. No actual OAuth consent/callback, MongoDB upsert or live GitHub App was used.
- Actual dedicated Linux isolated worker run [52589566500](https://github.com/keshav-const/ProjectX/actions/runs/52589566500): 11 live probes passed in 14.013s, both queued runtime fixtures passed the single integration test in 5.189s. One CPU, 512 MiB memory, swap off, PID cap 64 and empty final container inventory verified. Image `sha256:92ab00421cb85396ff82e9151725c4218ba2bfd5fc086d95ff3502716065f93a`. Scope remains controlled synthetic fixtures.
- Latest dedicated Linux run [52590184014](https://github.com/keshav-const/ProjectX/actions/runs/52590184014) on the final code commit also passed: 11 live probes in 15.007s and the two-runtime queued integration in 5.760s. Host controls and empty labeled container inventory were repeated. Image `sha256:b7ec52560031ad5de9ba40b91411548b0f6fea629349b6c7baf457cad27a0781`.
- Initial completed Chromium run [52590184022](https://github.com/keshav-const/ProjectX/actions/runs/52590184022) passed the production build and authenticated HTTP checks but failed locating the implicit fixture selector label. ADR-046 added an explicit accessible name and switched the browser locator to the combobox role. Earlier CI runs cancelled by subsequent incremental branch pushes are not counted as passes.
- **Successful actual Chromium run [52590883451](https://github.com/keshav-const/ProjectX/actions/runs/52590883451)** on `38f82e4`: production build, actual Auth.js session authentication and credential redaction/refusal, cancellation/interruption/retry/SSE, browser submissions and verified reports for both Python and TypeScript, two-user isolation, indexed context UI, public signed ingress/dedup and clearing stale context after signed revocation all passed. This is actual browser execution on the production build with synthetic Auth.js JWE sessions and a synthetic signed GitHub event, not real OAuth consent or a GitHub-generated webhook.
- The owner-enabled live App workflow [52590183856](https://github.com/keshav-const/ProjectX/actions/runs/52590183856) was skipped because the explicit owner opt-in is not configured. This is a genuine blocker, not a passing live integration. See [the secure setup and verification runbook](phase3-live-setup.md).

The OAuth leak identified in the earlier checkpoint is fixed. Retention has been implemented and tested with temporary state only; no user data was purged. Production distributed scheduling, operational backup/restore, TLS/hosting, observability, credential rotation and independent isolation review remain open. No deployment or merge performed.

The real App acceptance CLI is ready. A browser attempt to reach GitHub developer settings reached GitHub sign-in, not an authenticated developer settings page. The repository connector does not provide project-owned App secrets. No App registration, installation, OAuth consent or live webhook delivery has been performed; the owner must provision the App and credentials securely (and a hosted HTTPS endpoint for webhook delivery). No Phase 4 automation has been enabled.

## Owner setup and CI audit — 2026-12-30

The owner reports that a dedicated App has been installed, the key and IDs configured, and the environment restricted. The credential contents and repository variable settings were not inspected. The new code commit [`e2b5979`](https://github.com/keshav-const/ProjectX/commit/e2b5979f4a4fd1cbc1f87abb4d6d2f846f370100) adds non-sensitive stage diagnostics (ADR-048).

### Historical checks from the reported commit list

| Commit | Observed Actions conclusions |
| --- | --- |
| `afbe51b` | Chromium cancelled |
| `3fbb5fa` | runsc and Chromium cancelled; live App skipped |
| `6c1de51` | runsc passed; Chromium cancelled |
| `f16cfa4` | Chromium cancelled |
| `89b12b7` | runsc passed; Chromium failed locating fixture selector; live App skipped |
| `38f82e4` | Chromium passed after selector fix |
| `0d594fe` | Documentation only; no workflow triggered |

Five cancellations reflect the latest-wins concurrency policy, not five failed test assertions. Two skipped live jobs did not attempt authentication. The genuine Chromium failure was corrected and verified. The previous runs remain historical evidence; no history was rewritten and no old checks were rerun to change their color.

### Fresh acceptance checks on e2b5979

| Check | Observed conclusion |
| --- | --- |
| Investigator unit discovery | 67 tests, 56 passed, 11 opt-in live tests skipped locally |
| Service unit discovery | 31 tests, 30 passed, one opt-in live test skipped locally (includes eight focused App tests) |
| Node unit tests | 22 passed |
| TypeScript typecheck | Passed |
| [Dedicated runsc validation 52735900717](https://github.com/keshav-const/ProjectX/actions/runs/52735900717) | Passed: 11 actual probes (17.187 s), isolated queued Python and TypeScript integration (6.500 s), empty final container inventory. Candidate image `sha256:fc014a2e4fa5eeee29938d80ebfd85bf086978fe445ababe740c4cc2a8e9269c`. |
| [Authenticated Chromium 52735900667](https://github.com/keshav-const/ProjectX/actions/runs/52735900667) | Passed: production build, both fixture reports and evidence, owner isolation and indexed context, authenticated HTTP boundaries. Seeded sessions, not real interactive OAuth. |
| [Live App 52735900706](https://github.com/keshav-const/ProjectX/actions/runs/52735900706) | Skipped before any step. Same repository and branch checks passed in the other jobs; verify the repository-level `PROJECTX_PHASE3_LIVE_ENABLED` variable equals lowercase `true`. Credential and installation checks have not run. |

The user must verify the opt-in in [repository Actions variables](https://github.com/keshav-const/ProjectX/settings/variables/actions), not the environment's variables or secrets. Retry via the documented local CLI or a subsequent eligible, meaningful branch push once corrected. Do not remove the explicit opt-in or branch/environment restriction to bypass the skip.

Phase 3 remains **operationally incomplete**. Real read-only App acquisition, actual GitHub HTTPS event delivery with authenticated inbox persistence, real interactive OAuth with MongoDB, and deployment/security review are not yet verified. The Phase 4 plan remains documented; no automatic witness planning or execution has been enabled.

### Owner opt-in rerun

The owner added the repository-level opt-in. [Attempt 2 of run 52735900706](https://github.com/keshav-const/ProjectX/actions/runs/52735900706/attempts/2) (job 163240812636) started, completed exact-commit checkout, Node setup and dependency installation, then failed with `Missing owner-provisioned GitHub App configuration` before GitHub authentication. The owner's screenshot displayed the installation ID and repository opt-in but not the App ID variable. This establishes that the opt-in is resolved; it does not establish which credential was missing or validate the PEM. ADR-050 makes the two numeric-ID checks explicit before dependency installation and the final missing-secret error actionable. No secret value is logged. The hosted webhook and interactive OAuth gates remain pending.

### App ID corrected and real App authentication verified

The owner moved the App ID into the correct environment variable context. [Run 52743557357, attempt 1](https://github.com/keshav-const/ProjectX/actions/runs/52743557357/attempts/1) confirmed the missing numeric App ID preflight; [attempt 2](https://github.com/keshav-const/ProjectX/actions/runs/52743557357/attempts/2) (job 163244072065) passed the preflight, actual PEM signing, GitHub App registration, selected installation identity and exact read-only permissions. It failed at scoped pinned acquisition and token revocation before completing the index. The likely cause is the legacy installation token character validator, incompatible with GitHub's stateless token rollout. ADR-051 adds bounded opaque bearer handling and policy-coded diagnostics, verified with ten focused unit tests. A live acquisition and revocation pass is still required.

### Real GitHub App static acquisition accepted

[Live run 52744626190](https://github.com/keshav-const/ProjectX/actions/runs/52744626190) (job 163246143713) passed all actual owner-provisioned source gates on `a80a84bd772a672fc21a8d06ed785b0fe6203f72`:

- The private key signed the App JWT; the real GitHub API confirmed the App and matching selected installation with the exact read-only permissions.
- The minted installation credential was restricted to the approved repository and contents/metadata read; independent repository-list and repository-identity checks passed.
- The immutable commit/tree and selected blob SHA-1 identities were verified, then GitHub acknowledged installation token revocation.
- The syntax index contained 80 selected files and 360 symbols, with context search returning a result. 40 supported files were skipped by the selection budget. No repository code was executed.
- `installation_scope_verified=true`, `installation_token_revoked=true`, `webhook_delivery_verified=false`.

This is live external GitHub API evidence, not a simulated response. It proves the stateless-token compatibility change in the actual integration, but does not establish the exact token contents of the failed prior run; no token value or source was logged. The one-repository read-only scope and permission requirements remain unchanged.

The [fresh runsc validation 52744626150](https://github.com/keshav-const/ProjectX/actions/runs/52744626150) on the same commit passed all 11 dedicated probes (14.704 s) and the isolated queued two-runtime integration (5.727 s). Final labeled container inventory was empty. Candidate image: `sha256:5ebb1897fdc8472ef0c5705a36df505e9c7fdb3f4fd0661d704916e0cb48400f`. Local investigation-service discovery passed 32 tests with one intentional live skip. [Authenticated Chromium run 52744626139](https://github.com/keshav-const/ProjectX/actions/runs/52744626139) also passed the production build, authenticated HTTP boundaries, both fixture evidence reports, owner isolation and static context with synthetic sessions. All three latest CI workflows passed on the same code commit.

**Remaining acceptance:** real HTTPS webhook delivery plus authenticated inbox persistence, real interactive OAuth callback and MongoDB upsert, and production deployment/security approval. The source-only acceptance is complete, not the full hosted Phase 3. Keep Phase 4 witness execution disabled until appropriate review.

## Hosted OAuth/webhook preparation — 2026-12-30

The owner prefers hosted acceptance due to limited local RAM and needs fresh OAuth/Atlas credentials. The branch now has a development-only webhook relay, strict owner identity resolution, hosted read-only mode, protected identity proof and a single-container hosted image. The current code makes no real external OAuth request or live webhook claim. See [hosted setup](phase3-hosted-setup.md) and [persistence roadmap](persistence-roadmap.md).

| Evidence | Result |
| --- | --- |
| Local relay HTTP tests | 3 passed; exact-signed bytes, restricted route/headers, oversized-body refusal |
| Local identity/config tests and typecheck | Passed; owner scope, dedicated Atlas database, secret separation, grant restrictions |
| Local build and authenticated HTTP integration | Passed both fixtures, real encrypted synthetic sessions, owner-isolated context and hosted-mode write/model refusal |
| [Chromium 52749404001](https://github.com/keshav-const/ProjectX/actions/runs/52749404001), code `97d7def` | Passed production build and authenticated browser flow, including hosted owner-only/read-only boundary. Synthetic sessions are not OAuth/DB proof. |
| [Runsc 52749404340](https://github.com/keshav-const/ProjectX/actions/runs/52749404340), code `97d7def` | Passed 11 dedicated isolation probes (22.302 s), both queued runtime fixtures (8.213 s), empty final container inventory. Candidate image `sha256:2f4ad72401514522a9f013c6ab21e6b5a5402bcfa914e8f8acdbf85565ccaca5`. |
| [Hosted image 52750123469](https://github.com/keshav-const/ProjectX/actions/runs/52750123469), code `8917675` | **Passed actual Docker build/start on a disposable runner.** Container served production Next.js, rejected unauthenticated identity/job/GitHub ingress, accepted and deduplicated a signed synthetic issue, persisted exactly one inbox row and zero jobs, and confirmed private FastAPI is not listening on the container network interface. No worker, real OAuth or live MongoDB connection was used. |

The real App source acquisition from the previous checkpoint remains green. Actual public HTTPS delivery, real OAuth consent and persisted identity/owner mapping still require the owner-controlled hosting service, Atlas URI, OAuth App and webhook configuration. No platform account, paid hosting, credentials or deployment was created by the repository integration. Production persistence migration remains a separate recommendation (ADR-057), not an implemented RDS deployment.

## Fresh PostgreSQL acceptance checkpoint

The earlier MongoDB setup notes describe the legacy profile. For a new owner environment use the [PostgreSQL hosted setup](phase3-hosted-setup.md). The previous real read-only GitHub App acquisition remains valid as a separate check.

The production Next.js build and private FastAPI process exercised a real disposable PostgreSQL 17 database with separate restricted login users. The test authenticated a seeded encrypted session, verified the account and UUID, refused a cookie from another storage profile, blocked execution and deduplicated a signed synthetic event across the public ingress and internal inbox. A separate test recreated the API on the same database and observed the original event. These tests do not exchange an OAuth code with GitHub, prove managed TLS connectivity or receive an external delivery. The container smoke continues to check legacy profile compatibility.

### Reproduce the SQL HTTP test

Use an isolated, disposable PostgreSQL cluster bound only to loopback with a fresh database named projectx_test. This test creates database roles, generated test login credentials and synthetic data. Dispose of the entire cluster after running it. Never point these commands at managed development or production data.

1. Install npm dependencies and Python requirements for the service and PostgreSQL.
2. Set PROJECTX_TEST_DATABASE_URL and PROJECTX_MIGRATION_DATABASE_URL privately to the disposable test database. Use 127.0.0.1, explicit user and sslmode=disable on loopback.
3. Run `python -m database.migrate`, `npm run build` and `node tests/e2e/postgres.mjs`. The script installs the role bootstrap itself. It expects a fresh cluster without those roles.
4. For the broader test suite, run `python -m unittest discover -s database/tests -v` before the HTTP test. The suite drops and recreates the projectx schema. Set PROJECTX_TEST_PYTHON to the Python executable with both sets of dependencies if it is not on PATH.

### Verified GitHub Actions results on 8999d58

| Workflow | Observed result |
| --- | --- |
| [PostgreSQL 16 and 17](https://github.com/keshav-const/ProjectX/actions/runs/53141135951) | 23 database tests and three identity tests per engine. Production SQL HTTP integration passed on 17. |
| [Authenticated Chromium](https://github.com/keshav-const/ProjectX/actions/runs/53141135917) | Existing browser workflow passed with seeded sessions. |
| [Hosted acceptance image](https://github.com/keshav-const/ProjectX/actions/runs/53141135987) | Legacy container smoke passed. |
| [Dedicated runsc worker](https://github.com/keshav-const/ProjectX/actions/runs/53141135930) | Synthetic isolation probes and isolated worker test passed. |
| [Phase 4 planner](https://github.com/keshav-const/ProjectX/actions/runs/53141135929) | All 25 offline tests passed. |
