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
