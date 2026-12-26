# ProjectX V2 roadmap

## Milestone 1 — Evidence foundation (implemented)

- Preserve existing code review, auth and history; fix invalid perfect scores.
- Commit-pinned local Python unittest runner with repeated baseline/suspect observations.
- Versioned JSON report, local browser viewer, demo and tests.
- Record architecture decisions, scope and limitations.

## Milestone 2 — Supported runtime adapters and isolated execution (in progress)

See [execution security and incremental delivery](execution-security.md) for dependency order, threat model and non-negotiable live validation gates.

- Extend the witness contract to TypeScript (Node test/Vitest) with exactly one selected test and structured assertion evidence. Add dependency-lockfile manifests and runtime version checks.
- Choose and evaluate an isolation provider, record ADR, prove limits against malicious fixtures without exposing host credentials.
- Capture reproducible commands, dependency versions and image digest.
- Build controlled sandbox and artifact interfaces; validate kill/timeout/cancellation and cleanup. No hosted arbitrary execution before these gates.

## Milestone 3 — Investigation service and repository intelligence

- Separate authenticated FastAPI job API from Next.js UI; choose durable queue/state after comparing alternatives.
- GitHub App issue/PR intake, least-privilege authorization, commit snapshots; no branch races.
- AST symbol indexing, imports/call edges, targeted test and dependency retrieval. Start with supported language only.
- Persist job attempts, events, evidence provenance, budgets and owner-scoped artifacts. Stream status.
- Distinguish lifecycle state (queued/running/failed) from evidence verdict.

## Milestone 4 — Applied AI investigation loop

- LLM converts issue and code context into explicit hypothesis and bounded witness specification.
- Verify cited paths, lines and identifiers against immutable snapshots.
- Human approval before execution unless sandbox policy explicitly permits; run witness against both refs, deterministic evaluator sets verdict.
- Retry using observed feedback under strict token/time/attempt budget.
- Compare agent results with baseline; never inflate confidence or claim root cause merely from test failure.

## Milestone 5 — Evaluation and developer workflow

- Build reproducible, license-aware benchmark corpus of public issue/commit pairs and seeded defects. Hold back known fixes from agent context.
- Report reproducible success, false-confirmation rate, inconclusive rate, cost per confirmed case, median/p95 duration and reproducibility across machines.
- Add optional patch validation and PR check only after baseline evidence is trustworthy. No automatic merge.
- Add MCP tools for querying investigation status and fetching evidence only after API auth and schemas are stable.
- Document deployment, observability, threat model, operational runbooks and measured results; publish resume bullets only for completed, demonstrated work.
