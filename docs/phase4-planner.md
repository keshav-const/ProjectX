# Phase 4 — Applied AI investigation planner (offline development)

The owner has authorized the Phase 4 implementation to proceed while live Phase 3 acceptance remains outstanding. PostgreSQL runtime adapters, roles, actual GitHub OAuth and HTTPS webhooks, production artifact storage, and the independent sandbox-security gate remain separate prerequisites for hosted operation. The current fixture-only API/worker is unchanged. No untrusted repository or generated witness may execute on the application host.

## Step 1 — Grounded context

```mermaid
flowchart LR
  A[Operator-selected known-good commit] --> C[Verified source bytes and static syntax index]
  B[Operator-selected suspect commit] --> C
  I[Bounded issue text] --> D[Deterministic lexical retrieval]
  C --> D
  D --> E[Exact line and blob citations for both revisions]
  E --> F[Context digest]
```

`investigation_planner/context.py` takes two in-process `SourceSnapshot` objects acquired by the existing read-only GitHub adapter, or explicitly trusted fixture tooling. It cannot fetch or execute repo code. Recompute the Git blob SHA-1 over the exact UTF-8 byte sequence (Git object identity, not modern collision-resistant attestation); reject mismatched, unsafe or colliding paths, oversize input, mismatched repositories or equal commits. The acquisition boundary establishes commit/tree membership; a partial snapshot and blob digest alone cannot prove that membership. Known-good is an explicit operator designation, never inferred from a PR base.

Reuse the static Python AST/TypeScript syntax parser to avoid inventing symbol names. Retrieve up to four complete citation spans per revision, max 24 lines and 2,048 UTF-8 bytes each. Score lexical overlap with issue text in symbol, path and snippet; deterministic order. No random fallback, no partial-line citations, omit ambiguous nonstandard terminators/oversize definition lines. Bind role, exact commit, path, Git blob ID, identifier, start/end lines and snippet to a SHA-256 citation ID. The overall context digest binds all spans and source/issue identities. Verify the exact digest at every downstream planning/approval boundary.

**Alternatives:** Embeddings/vector DB (not necessary before measuring lexical retrieval; introduces external cost and retrieval evaluation); entire repository in the prompt (privacy/budget and focus); model-supplied line numbers/file IDs (hallucinations); trusting a PR base as known-good (may contain the same defect). The selective index can miss relevant files or dynamic behavior; insufficient evidence should lead to abstention, not increased confidence. Raw issue text, comments and code are untrusted data, including instructions inside them. No provider egress is enabled by this step.

## Reproduce

Install existing service requirements and Node/TypeScript dependencies as specified in the service runbook, then:

```sh
python -m unittest discover -s investigation_planner/tests -v
```

All tests use synthetic source; no GitHub/DB/model credentials. Dedicated Phase 4 CI tests the exact public feature-branch commit.

## Step 2 — Structured proposal and witness specification

The model output is a strict Pydantic `phase4-plan-1` JSON object: context digest, at most three hypotheses or an explicit abstention, each with a short explanation, two to four citation IDs covering both revisions and a descriptive witness specification. Witness fields are runtime, existing fixed test selector, suspect target citation, scenario, and expected behavior on each side. It **cannot supply executable code, paths, shell commands, dependency installation, tool access or a verdict**. The local validator checks all bounds (including a 16 KiB raw output limit), rejects unknown/duplicate JSON keys, binds the response to the exact context digest, rejects invented/duplicate citations, requires both revision roles, checks target and runtime and validates the existing narrow test-selector contract. The backend—not the model—resolves citation IDs to original path/line/symbol/blob identity. Text may still be malicious or false, so a schema-valid plan is merely a proposal, never permission to execute.

The provider schema is a conservative structural JSON Schema subset; full semantic and length validation runs locally even when structured output is supported. An explicit abstention is valid; no matching source or false grounding must not become a confirmed result.

## Step 3 — Model boundary and bounded retries

`model.plan` accepts an asynchronous model protocol, with default limits of two attempts, 1,800 completion tokens per request, 32,000 cumulative reported tokens and a 35-second wall deadline. Explicit bounds on configuration prevent runaway loops. It refuses to contact any model if the retrieved context lacks either revision. Reserve bounded input bytes (including schema and message framing) before dispatch, cap completion tokens at request time, and check provider-reported metering before accepting results or retrying. Byte reservation is deliberately conservative, **not an exact tokenizer or a guaranteed provider billing ceiling**. If usage is unknown, a request times out/refuses, or the provider returns an invalid transport envelope, stop (a failed call might still be billed). Only a successfully metered but semantically invalid proposal can be retried, passing a fixed local rejection code, never raw output or error messages. No tool calls, no fallback model, no background retries.

The optional `OpenAIPlanner` uses the existing project's Chat Completions API family, strict structured output (`response_format.json_schema`), `store: false`, `max_completion_tokens`, fixed HTTPS endpoint, bounded uncompressed response, no redirects, and a dedicated operator composition with `trust_env=False`. It needs explicit `permit_source_egress=True`, `OPENAI_API_KEY` and an explicitly selected compatible `PROJECTX_PHASE4_MODEL` in the private operator environment. Do not put source, prompts, provider responses or keys in logs or Git. `store:false` is a request option, not a guarantee of zero provider retention; review data policy/access rights before sending repository source. No remote model call has been made. The operator must choose a supported model and approve actual source egress before enabling it; this has not been wired to an API or worker.

References: [Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=chat) and [Chat Completions API](https://developers.openai.com/api/reference/cli/resources/chat/subresources/completions/methods/create).

## Step 4 — Review binding and actual trusted fixture evidence

`evidence.bind_review` requires explicit approval of the chosen proposal, fixture test selector and exact witness bytes. Its digest binds context/plan, hypothesis index, two commit IDs, runtime, witness SHA-256, repeats and timeout. This is a local integrity reference, **not** a signed attestation, authenticated human-approval record or authorization token. It cannot execute anything. `evidence.correlate` accepts only the expected runner/report version and trusted-local mode, checks exact review identities and one observation for each role/attempt, validates failure signatures, independently re-runs the existing deterministic classifier and rejects a mismatching claimed verdict. The feedback digest and aggregate status counts contain no raw execution logs or code. Report integrity is not proof of origin; do not accept caller-uploaded reports as authenticated evidence.

Run the scripted model / real differential fixture demo (no keys):

```sh
python -m investigation_planner.demo --fixture payment-python
python -m investigation_planner.demo --fixture payment-python --approve-trusted-fixture
python -m investigation_planner.demo --fixture payment-typescript --approve-trusted-fixture
```

The first invocation stops at `awaiting_review`, with no execution. The latter two create new temporary Git repositories from *only* the repository-owned synthetic source constants, build context from their exact commit/tree/blob IDs, validate a **scripted** model proposal, bind explicit review of the compiled-in witness and run the existing engine with two attempts per side. The real observations show two passes on the known-good and two identical assertion failures on the suspect for each fixture, giving `reproduced`. Only the fixed original witness is ever executed; model scenario prose is not code. The demo emits metadata/counts and destroys the temporary repository, without retaining secrets or raw logs. It proves a closed path for trusted fixtures, **not** live LLM usefulness, arbitrary repository execution, production sandbox security, or root cause. No queue or hosted endpoint has been modified.


## Step 5 — Bounded feedback and follow-up

`PlanningSession` shares one absolute monotonic deadline, attempt cap and cumulative reported token budget across the initial pass and at most one evidence-guided follow-up. It independently correlates the reviewed report and rejects a binding from a different proposal/session. A reproduced witness stops further calls; an inconclusive or not-reproduced witness may trigger a new proposal only when sufficient budget remains. Send aggregate counts and validated previous hypothesis as untrusted data; never send raw execution logs. An exactly unchanged witness specification is rejected; changed descriptive prose does not prove a genuinely distinct executable witness. The new proposal requires fresh review and is not executed automatically. Accounting includes the initial call and any metered validation retries. The short in-memory deadline also includes review/execution time: this is intentional for the local development path, not a practical hosted human-review SLA. A future durable session must define active model time versus review wait windows, persist budget/approval transitions transactionally, and recover without repeating calls after unknown usage.

**Alternatives:** Unbounded autonomous loop (cost and unsafe execution); ask model to decide when it reproduced (not evidence); a fresh budget per attempt (allows repeated cost expansion); raw logs in prompts (privacy and injection risk). Use independent feedback and one bounded session instead. Test the feedback path using synthetic engine reports, including not-reproduced, inconclusive, successful reproduction, session mismatch, exhausted budget, unchanged specification and expired deadline. The real fixture demos only use compiled-in witnesses, not generated tests.

## Remaining acceptance gates

- Opt-in live model tests with operator-approved source egress, supported model, real usage and quality evaluation.
- General witness generation, review and independently approved isolation policy; no generated witness is executed by this implementation.
- PostgreSQL runtime adapters/roles, actual GitHub OAuth and HTTPS webhook acceptance, durable authenticated approval and session accounting, deployed evidence provenance, quotas and worker security acceptance.
- Benchmark against a non-agent baseline in Milestone 5; no precision, cost savings or production accuracy claims until measured.

Offline planner tests and real trusted fixture demos require no new owner credentials. Follow-up tests use synthetic reports rather than a real second generated witness.

## Offline validation checkpoint

On the feature branch, all five incremental planner workflows passed: [context](https://github.com/keshav-const/ProjectX/actions/runs/53110022464), [proposal](https://github.com/keshav-const/ProjectX/actions/runs/53110205006), [model boundary](https://github.com/keshav-const/ProjectX/actions/runs/53110484656), [evidence](https://github.com/keshav-const/ProjectX/actions/runs/53110768681), [shared session budget](https://github.com/keshav-const/ProjectX/actions/runs/53111167205). The last workflow tested commit `4bb01abe379f28db021f99e6f1507f83e6b58785` without owner credentials.

Local regression results on that same tree:

| Suite | Passed | Skipped |
|---|---:|---:|
| Phase 4 planner | 23 | 0 |
| Node application | 37 | 0 |
| Investigation service | 33 | 1 |
| Investigator | 56 | 11 |
| Total | 149 | 12 |

TypeScript typecheck also passed. Skipped opt-in live tests were not treated as passing. Both standalone trusted fixture demos were rerun on the final implementation: 2/2 known-good passes and 2/2 suspect assertion failures each, verdict `reproduced`; no live LLM, arbitrary repository or generated witness execution. This is an offline development checkpoint, not completion of production acceptance.

## Operator-only synthetic model check

Set OPENAI_API_KEY and PROJECTX_PHASE4_MODEL privately in the operator environment only. Each invocation of `python -m investigation_planner.provider_check --fixture payment-python --allow-synthetic-source` permits one potentially billable call. Substitute payment-typescript for the other fixture. The only source sent is the selected repository-owned synthetic payment example. No GitHub credentials are required. Use a model supporting the configured structured response format. Exit 0 means a locally valid proposal cited the expected suspect symbol and runtime. Exit 1 covers other model outcomes, including abstention. Exit 2 indicates a setup or command failure. Record provider/model version, aggregate counts and usage separately. No live invocation was made during implementation. A passing result establishes neither causal accuracy nor execution safety.

## Durable review of fixed fixtures

Migration 0004 stores the exact synthetic context, proposal, selected witness and policy as a digest-bound manifest. This path uses scripted proposals. It is available only to the private PostgreSQL API and operator. The hosted intake and browser bridge expose no review endpoint.

1. With the worker role and PROJECTX_WORKER_DATABASE_URL, run `python -m investigation_planner.reviews prepare --owner UUID --fixture payment-python`. Use a persisted owner UUID. Keep the returned review ID.
2. On the private API, GET `/v1/fixture-reviews/{review_id}` using a valid short-lived service assertion for that owner. Inspect the source, proposal, witness, policy and digest. No owner field is accepted from the request body.
3. POST application/json to the same route with exactly `{"decision":"approve","manifest_digest":"<64 hex characters>"}` or use reject. The database permits one decision within 24 hours. No automatic execution occurs.
4. An operator may run `python -m investigation_planner.reviews consume --review UUID` once. The current fixture must reproduce the manifest digest. Consumption commits before execution. A crash after consumption requires a new review. No generated code, arbitrary repositories, live model sessions or hosted worker are supported here. The local demo remains an independent operator test.

The private service authenticates the requesting service assertion. There is no human-facing approval UI or external signing service. This table does not persist the in-memory model budget. Use the SQL role bootstrap after applying all four migrations. For existing role installations apply only the review grants after migration 0004.
