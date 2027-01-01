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

## Next steps

- Strict proposal and witness-specification validation against offered citations, no shell/code/tool fields or model verdict.
- Explicit opt-in model adapter, budget/deadline and retry control; synthetic transport tests before any live provider use.
- Review/approval manifest and deterministic evidence correlation; closed-loop trusted fixture demo only.
- Live model validation and hosted persistence/execution only after the relevant operator/security gates.

## Step 2 — Structured proposal and witness specification

The model output is a strict Pydantic `phase4-plan-1` JSON object: context digest, at most three hypotheses or an explicit abstention, each with a short explanation, two to four citation IDs covering both revisions and a descriptive witness specification. Witness fields are runtime, existing fixed test selector, suspect target citation, scenario, and expected behavior on each side. It **cannot supply executable code, paths, shell commands, dependency installation, tool access or a verdict**. The local validator checks all bounds (including a 16 KiB raw output limit), rejects unknown/duplicate JSON keys, binds the response to the exact context digest, rejects invented/duplicate citations, requires both revision roles, checks target and runtime and validates the existing narrow test-selector contract. The backend—not the model—resolves citation IDs to original path/line/symbol/blob identity. Text may still be malicious or false, so a schema-valid plan is merely a proposal, never permission to execute.

The provider schema is a conservative structural JSON Schema subset; full semantic and length validation runs locally even when structured output is supported. An explicit abstention is valid; no matching source or false grounding must not become a confirmed result.

## Step 3 — Model boundary and bounded retries

`model.plan` accepts an asynchronous model protocol, with default limits of two attempts, 1,800 completion tokens per request, 32,000 cumulative reported tokens and a 35-second wall deadline. Explicit bounds on configuration prevent runaway loops. It refuses to contact any model if the retrieved context lacks either revision. Reserve bounded input bytes (including schema and message framing) before dispatch, cap completion tokens at request time, and check provider-reported metering before accepting results or retrying. Byte reservation is deliberately conservative, **not an exact tokenizer or a guaranteed provider billing ceiling**. If usage is unknown, a request times out/refuses, or the provider returns an invalid transport envelope, stop (a failed call might still be billed). Only a successfully metered but semantically invalid proposal can be retried, passing a fixed local rejection code, never raw output or error messages. No tool calls, no fallback model, no background retries.

The optional `OpenAIPlanner` uses the existing project's Chat Completions API family, strict structured output (`response_format.json_schema`), `store: false`, `max_completion_tokens`, fixed HTTPS endpoint, bounded uncompressed response, no redirects, and a dedicated operator composition with `trust_env=False`. It needs explicit `permit_source_egress=True`, `OPENAI_API_KEY` and an explicitly selected compatible `PROJECTX_PHASE4_MODEL` in the private operator environment. Do not put source, prompts, provider responses or keys in logs or Git. `store:false` is a request option, not a guarantee of zero provider retention; review data policy/access rights before sending repository source. No remote model call has been made. The operator must choose a supported model and approve actual source egress before enabling it; this has not been wired to an API or worker.

References: [Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=chat) and [Chat Completions API](https://developers.openai.com/api/reference/cli/resources/chat/subresources/completions/methods/create).
