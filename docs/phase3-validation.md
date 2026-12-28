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
