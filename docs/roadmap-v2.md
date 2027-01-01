# ProjectX V2 roadmap

## Milestone 1 — Evidence foundation (implemented)

- Preserve existing code review, auth and history; fix invalid perfect scores.
- Commit-pinned local Python unittest runner with repeated baseline/suspect observations.
- Versioned JSON report, local browser viewer, demo and tests.
- Record architecture decisions, scope and limitations.

## Milestone 2 — Supported runtime adapters and isolated execution (in progress)

See [execution security and incremental delivery](execution-security.md) for dependency order, threat model and non-negotiable live validation gates.

- [x] Bounded process lifecycle, output limits, commit-pinned archive validation and root dependency descriptor digests.
- [x] Native Node 24.12+ exported TypeScript witness adapter (trusted local; no Vitest or package install), runtime versions, schema 1.1 and backward-compatible viewer.
- [x] Select and document experimental gVisor candidate; enforce immutable local image ID and fixed command policy.
- [x] Implement stdin transport, daemon preflight, explicit container cleanup, result validation and candidate evidence labels; mocked lifecycle tests.
- [x] Add reproducible demos and opt-in initial live-worker probe suite.
- [x] Run real dedicated Linux runsc probes; verify CPU, memory/swap, PID, writable disk, controlled egress, cancellation and cleanup. Do not infer live enforcement from mocks.
- [x] Validate durable controller interruption and planned daemon restart reconciliation for a stopped orphan on a dedicated worker.
- [x] Isolated Node adapter and narrow verified offline npm package-lock provisioning, tested on the dedicated worker.
- [ ] Approve immutable worker/image provenance, security review, resource benchmarks and artifact authenticity before untrusted execution or hosted endpoints.

Phase 2 implementation is available on the feature branch. Dedicated synthetic live validation has demonstrated specific controls. Security acceptance remains blocked on independent review, release provenance and hosted-use gates. See the [validation checkpoint](phase2-validation.md) for actual test results, published milestones and remaining debt.

## Milestone 3 — Investigation service and repository intelligence (live static acquisition accepted; hosted acceptance pending)

- [x] Internal authenticated FastAPI job API and Next.js BFF; strict fixture-only contracts.
- [x] Single-host transactional SQLite queue, owner-scoped job state, cancellation, retries, fencing, events and recovery.
- [x] Independent synthetic worker, optional experimental runsc profile, content-addressed evidence and client report validation.
- [x] Signed, allowlisted GitHub App issue/PR inbox and read-only pinned GitHub commit/tree/blob acquisition adapter; mock transport tests.
- [x] Native Python/TypeScript syntax indexing, best-effort import edges and syntactic calls, bounded source/test context retrieval.
- [x] Operator index publication, owner-scoped context API, SSE progress and Next.js investigation dashboard.
- [x] API/worker integration tests, metadata-only request logging and real local two-process HTTP smoke.
- [x] Narrow signed public webhook ingress, persisted negative authorization tombstones, strict one-repository token scope validation and token revocation after acquisition.
- [x] Server-only OAuth credential retrieval, authenticated production-build HTTP integration with real encrypted synthetic Auth.js sessions, offline (dry-run-first) reference-safe source retention and owner-scoped UI state.
- [x] Actual production-build Chromium authenticated seeded-session acceptance (both fixtures, evidence, owner isolation, indexed context and revocation refresh).
- [x] Owner-provisioned live App validation CLI, optional environment-protected Actions gate and secure configuration runbook.
- [x] Real read-only GitHub App source acquisition with owner-provisioned credentials. [Live run 52744626190](https://github.com/keshav-const/ProjectX/actions/runs/52744626190) verified actual App/installation permissions, pinned Git objects, scope, revocation and static index/search (80 files, 360 symbols).
- [x] Extract the OAuth identity store contract and test credential-free persistence failure/duplicate-race behavior.
- [x] PostgreSQL-first schema foundation: versioned identity/grant, inbox/index and fixture-only job tables; disposable PostgreSQL 16/17 CI without owner credentials. Schema implementation does not indicate runtime migration. See [development guide](postgresql-development.md).
- [x] PostgreSQL identity, inbox, index and fixture queue adapters, separate role bootstrap and restricted-login production HTTP test.
- [ ] Managed database deployment, legacy-data decision and cutover. See [persistence roadmap](persistence-roadmap.md).
- [ ] Real HTTPS GitHub webhook delivery and authenticated inbox persistence.
- [ ] Real interactive GitHub OAuth consent, callback, persisted unique user identity in the selected database and full signed-in hosted browser acceptance. Automated seeded-session testing does not replace the real provider flow.
- [ ] Production persistence/queues, multi-worker coordination, distributed tracing, signed artifacts, quotas, deployment and untrusted-execution security approval. SQLite is intentionally a single-host prototype.

See [service runbook](phase3-service.md), [validation evidence](phase3-validation.md) and [live setup](phase3-live-setup.md). No arbitrary repository/witness execution, external deployment or automatic AI generation.

## Milestone 4 — Applied AI investigation loop (offline development checkpoint)

- [x] Retrieve bounded issue-relevant source context and immutable citations for both explicitly selected revisions.
- [x] Strictly validate structured hypotheses, abstention, citations and data-only witness specification.
- [x] Provider interface, opt-in bounded OpenAI transport and metered-request budget; scripted responses and mock HTTP tests.
- [x] Local explicit review binding and deterministic correlation; real Git-pinned Python and TypeScript trusted fixture executions, no model-generated code.
- [x] One evidence-guided follow-up using aggregate observations and shared attempt/token/time budget; synthetic feedback tests.
- [ ] Actual consented LLM integration and quality/usage acceptance; no live model request yet.
- [x] One-request model check CLI and private PostgreSQL fixture review with owner decisions and single-use redemption.
- [ ] Browser approval, durable model accounting, general witness generation, independently approved isolation, signed artifact provenance and hosted integration.
- [ ] Compare with non-agent baseline in Milestone 5, measure false confirmations and do not claim root cause from a failing witness.

See [Phase 4 planner](phase4-planner.md). The offline components are not yet exposed by the hosted API or worker, and none of the remaining Phase 2/3 acceptance gates are waived.

## Milestone 5 — Evaluation and developer workflow

- Build reproducible, license-aware benchmark corpus of public issue/commit pairs and seeded defects. Hold back known fixes from agent context.
- Report reproducible success, false-confirmation rate, inconclusive rate, cost per confirmed case, median/p95 duration and reproducibility across machines.
- Add optional patch validation and PR check only after baseline evidence is trustworthy. No automatic merge.
- Add MCP tools for querying investigation status and fetching evidence only after API auth and schemas are stable.
- Document deployment, observability, threat model, operational runbooks and measured results; publish resume bullets only for completed, demonstrated work.

The owner-only PostgreSQL hosted acceptance profile is documented in [hosted setup](phase3-hosted-setup.md). It is deliberately intake-only: a public HTTPS webhook and OAuth callback are not approval to run user code or model-driven tests.
