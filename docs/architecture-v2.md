# ProjectX V2 architecture and implementation status

## Product goal

Provide verifiable evidence of software regressions, especially AI-generated backend changes. The human-facing product answers: **what failed, under which commit, with what reproducible test, and what remains uncertain?**

## Current trusted-local execution path (milestone 2)

```mermaid
flowchart LR
  A[Trusted local repo + two Git refs] --> B[Resolve commit IDs]
  W[Operator-authored Python or TS witness] --> C[Hash witness bytes]
  B --> D[Validated pinned archives + manifests]
  C --> E[Fixed runtime + bounded subprocess]
  D --> E
  E --> F[Structured observations]
  F --> G[Deterministic verdict]
  G --> H[Versioned JSON report]
  H --> I[Next.js local file viewer]
```

The original reviewer remains independent:
GitHub auth and repository selection → selected source files → five LLM specialist calls → strict output + coverage gate → scores and hypotheses → MongoDB history. An incomplete selection due to fetch failure or failed required model run returns 502 without persisting a score. The original cap is still a sample, not a full graph. Model findings are explicitly not reproduced.

### Modules and ownership

| Path | Responsibility |
|---|---|
| `lib/scoring.ts` | Validate selected review coverage; aggregate weighted scores only when complete |
| `lib/orchestrator.ts` | Existing parallel specialist orchestration; defer scoring to coverage gate |
| `app/api/analyze*/route.ts` | Preserve existing authorization; handle incomplete review safely |
| `investigator/snapshot.py` | Stream, validate and hash immutable archives; root dependency descriptor manifest |
| `investigator/process.py` | Bounded POSIX output, timeout, cancellation and process-group lifecycle |
| `investigator/engine.py` | Resolve commits, snapshot, execute repeated witness, classify evidence |
| `investigator/sandbox_policy.py`, `investigator/sandbox.py`, `investigator/sandbox_guest.py` | Experimental fixed gVisor policy, daemon preflight, staged stdin, guest execution and verified cleanup (trusted fixtures only) |
| `investigator/runtime.py` | Fixed runtime version, selector and command contract |
| `investigator/harness.py`, `investigator/harness-node.mjs` | Execute one Python method or exported native Node TypeScript witness; emit structured status |
| `investigator/__main__.py` | Explicitly trusted local CLI; write report once |
| `investigator/demo.py` | Generate original synthetic repo and execute actual differential witness |
| `lib/investigationReport.ts` | Validate imported report and recalculate verdict consistency |
| `app/investigations/page.tsx` | Client-only report inspection; no upload, code execution or automatic trust |
| `tests/`, `investigator/tests/` | Deterministic regression and integration tests |

### Evidence contract (schema 1.1; viewer supports 1.0)

Phase 2 adds `input_manifests` with each exact archive SHA-256, byte/file counts and root dependency descriptor hashes. A report identifies the two resolved commit IDs, witness name/test ID/SHA-256, runner and schema versions, Python version/OS/architecture, configured repeats and timeout, timestamp, verdict and observations. Each observation identifies its role, commit, attempt, measured wall time (including archive setup), status, assertion signature or null, and truncated detail/stdout/stderr. Report contains no witness source file itself; keep the witness beside the report to re-run.

- `reproduced`: all known-good attempts pass; all suspect attempts fail at the same asserted witness line with the same error type/message. Minimum two attempts per side.
- `not_reproduced`: all attempts on both sides pass.
- `inconclusive`: all other outcomes (environment/setup failures, skipped tests, timeouts, flaky or different assertions, baseline failure).

This is a narrow differential observation. It does not establish the exact offending line, causal patch or general code correctness. A locally imported report can be edited by its owner; the viewer checks consistency, not cryptographic origin.

### Security and deployment boundaries

Local runner: only explicitly trusted, locally present Git repositories and witness files. POSIX subprocesses are **not an OS sandbox**. Network and host filesystem remain accessible to code, and filesystem/disk quotas are not enforced. No LLM-generated source is automatically executed. The subprocess receives a minimized environment but can still access host resources; run it only where this is acceptable. Experimental Python and Node Docker/runsc selection is available only for explicitly trusted inputs on a dedicated worker; dedicated synthetic live probes have passed, but general containment and production security are not established; no fallback is allowed. No public execution endpoint. Review report logs before sharing; they may contain code or sensitive strings.

Existing review still sends repository code to the model provider with the existing authorization and privacy model. Do not grant new permissions for the V2 local viewer. Future hosted execution requires its own isolation policy, no host mounts, scoped credentials, signed artifacts, SSRF/egress controls, rate/tenant limits, quotas, cancellation, and a threat model covering dependency scripts and repository prompt injection. Secrets must never be handed to the model or sandbox.

## Experimental isolation path

The candidate transport adds explicit local Docker/runsc preflight, immutable image selection, bounded stdin staging, fixed guest harness and verified cleanup. It accepts only trusted Python/TypeScript fixtures until the live gates pass. The Node profile checks the actual guest version without a host Node probe. Candidate results are labeled experimental in the report viewer. See [execution security](execution-security.md) and [observed validation results](phase2-validation.md).

## Target architecture (not yet implemented)

```mermaid
flowchart TD
  A[Next.js GitHub Issue / PR intake] --> B[Authenticated investigation API]
  B --> C[Durable job state + scheduler]
  C --> D[Commit-pinned source + symbol index]
  D --> E[Bounded LLM hypothesis planner]
  E --> F[Witness generation]
  F --> G[Isolated execution adapter]
  G --> H[Independent deterministic validator]
  H -->|Retry within budget| E
  H --> I[Content-addressed evidence]
  I --> J[Investigation timeline]
```

See [decision.md](../decision.md) for choices and alternatives; [roadmap](roadmap-v2.md) for release gates.

The candidate worker additionally maintains a controller-owned durable single-worker lease and pending container journal. The operator-only reconciler uses the recorded daemon/container identities and explicit quiescence confirmation, rather than deleting by label alone. See [worker recovery](execution-security.md#durable-single-worker-recovery); these controls are not distributed orchestration.


## Phase 3 implemented internal service (development scope)

```mermaid
flowchart LR
  A[Next.js authenticated browser] --> B[Server-side BFF]
  B --> C[Internal FastAPI API]
  C --> D[(SQLite jobs and events)]
  D --> E[Independent leased worker]
  E --> F[Existing investigator]
  F --> G[Trusted synthetic local or opt-in runsc]
  E --> H[Private content-addressed artifacts]
  H --> C
  D --> C
  I[Signed GitHub App webhook] --> W[Fixed public Next.js webhook ingress]
  W --> J[Owner-scoped inbox and revocation tombstones]
  J --> K[Operator-only read-only pinned source indexing]
  K --> H
```

The API does not invoke a subprocess or accept user-generated source. A job completion is distinct from the evidence verdict. The GitHub App adapter only retrieves authorized immutable source for static analysis, with operator authorization and explicit revision selection; it cannot enqueue execution jobs. The native AST index is selective and syntactic. The legacy profile uses private single-host SQLite and local artifacts. The SQL profile below also uses local artifact files. See [Phase 3 runbook](phase3-service.md).

### Phase 3 credential and data lifecycle hardening

Public webhook ingress and authenticated browser job operations are separate routes. The ingress checks a raw-byte signature and forwards only the fixed internal webhook endpoint; both layers verify signatures. The browser session no longer serializes the OAuth provider credential; existing review APIs resolve it server-side from the encrypted cookie and require matched identity. The GitHub App private key lives only in operator acquisition, with single-repository token verification and post-acquisition revocation. Installation tombstones hide previous source metadata and block further indexing. Offline retention removes eligible old or revoked references without deleting live job evidence. The synthetic-session test harness creates real Auth.js JWEs out of process; no in-app test login is introduced. See [live setup](phase3-live-setup.md) for the distinct external integration gates.

### Production persistence direction

The opt-in PostgreSQL profile uses a separate login per process. Auth.js upserts users by immutable GitHub ID. The hosted supervisor exposes the private inbox on loopback with execution disabled. Private development adds SQL jobs, fenced attempts, cursor events and operator indexes. The queue commits before execution. The filesystem remains the private artifact store. A storage marker protects SQL references from legacy SQLite cleanup. The [development guide](postgresql-development.md) covers configuration and [persistence roadmap](persistence-roadmap.md) records remaining cutover work.

## Phase 4 implemented offline planner (development scope)

```mermaid
flowchart TD
  A[Two authorized pinned source snapshots] --> B[Static symbol index and bounded lexical retrieval]
  I[Issue text] --> B
  B --> C[Immutable citation IDs and context digest]
  C --> D[Bounded model protocol]
  D --> E[Local schema and grounding validation]
  E --> F[Explicit review binding]
  F --> G[Trusted fixture engine only]
  G --> H[Independent report correlation and verdict]
  H -->|Not reproduced or inconclusive; budget remains| D
  H --> J[Metadata and aggregate evidence]
```

| Module | Responsibility |
|---|---|
| `investigation_planner/context.py` | Verify bounded source snapshots; deterministic issue relevance and citation digests |
| `investigation_planner/proposal.py` | Validate strict structured proposal, allowed citations, bounded witness specification or abstention |
| `investigation_planner/model.py` | Provider-independent request limits and metered validation retry |
| `investigation_planner/openai_provider.py` | Explicit opt-in provider transport; no tools or implicit source egress |
| `investigation_planner/evidence.py` | Explicit fixture review metadata and deterministic report consistency checks |
| `investigation_planner/session.py` | One in-memory initial/follow-up planning budget; aggregate feedback only |
| `investigation_planner/demo.py` | Scripted model plus actual trusted synthetic Git fixture execution |

A model response is a hypothesis, not evidence. The planner generates descriptions, not executable source. The demo wires original compiled-in witnesses to the existing local investigator after explicit review. The session is an in-process component and has no API route or persistent state; follow-up is unit-tested with synthetic reports. The real provider has not been called. See [planner runbook](phase4-planner.md) for the boundaries and operational gates. The private PostgreSQL API persists decisions on fixed fixture manifests. An operator consumes an approval once, after checking that the exact preview is unchanged. Browser approval, durable model budget tracking, real OAuth and webhook delivery, and untrusted execution approval remain pending.
