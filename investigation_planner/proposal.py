"""Strict, data-only model proposals, grounded in a single offered context."""
import json
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from .context import PlanningContext, digest
from investigator.runtime import validate_selector

MAX_PLAN_BYTES = 16 * 1024
Hash = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=400)]
Explanation = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1200)]


class ProposalError(ValueError):
    """Bounded, fixed rejection code, never raw LLM response contents."""
    def __init__(self, code):
        self.code = code
        super().__init__(code)


class StrictModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)


class WitnessSpec(StrictModel):
    # Deliberately describes behavior; no source, command, path, dependency,
    # environment, tool or runtime arguments from the model are executable.
    runtime: Literal["python-unittest", "node-typescript"]
    test_id: Annotated[str, StringConstraints(min_length=6, max_length=160)]
    target_citation_id: Hash
    scenario: Explanation
    expected_known_good: ShortText
    expected_suspect: ShortText


class Hypothesis(StrictModel):
    summary: ShortText
    explanation: Explanation
    citation_ids: Annotated[tuple[Hash, ...], Field(min_length=2, max_length=4)]
    witness: WitnessSpec


class Proposal(StrictModel):
    schema_version: Literal["phase4-plan-1"]
    context_digest: Hash
    hypotheses: Annotated[tuple[Hypothesis, ...], Field(max_length=3)]
    abstention_reason: ShortText | None

    @property
    def sha256(self):
        return digest(self.model_dump(mode="json"))


def _unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ProposalError("duplicate_json_key")
        result[key] = value
    return result


def _reject_constant(_value):
    raise ProposalError("invalid_json_constant")


def validate_proposal(raw: str, context: PlanningContext) -> Proposal:
    if not isinstance(raw, str):
        raise ProposalError("invalid_schema")
    try:
        size = len(raw.encode("utf-8"))
    except UnicodeError:
        raise ProposalError("invalid_schema") from None
    if size > MAX_PLAN_BYTES:
        raise ProposalError("output_budget")
    try:
        json.loads(raw, object_pairs_hook=_unique_keys, parse_constant=_reject_constant)
        proposal = Proposal.model_validate_json(raw)
    except ProposalError:
        raise
    except (ValueError, RecursionError, ValidationError, UnicodeError):
        raise ProposalError("invalid_schema") from None
    if proposal.context_digest != context.sha256:
        raise ProposalError("context_mismatch")
    if bool(proposal.hypotheses) == bool(proposal.abstention_reason):
        raise ProposalError("invalid_abstention")
    spans = {span.id: span for span in context.spans}
    seen = set()
    for hypothesis in proposal.hypotheses:
        ids = hypothesis.citation_ids
        if len(ids) != len(set(ids)) or any(key not in spans for key in ids):
            raise ProposalError("invalid_citation")
        if {spans[key].role for key in ids} != {"known_good", "suspect"}:
            raise ProposalError("missing_revision")
        target = spans.get(hypothesis.witness.target_citation_id)
        if target is None or target.id not in ids or target.role != "suspect":
            raise ProposalError("invalid_target")
        runtime = hypothesis.witness.runtime
        if (runtime == "python-unittest") != target.path.endswith(".py"):
            raise ProposalError("runtime_mismatch")
        try:
            validate_selector(runtime, hypothesis.witness.test_id)
        except ValueError:
            raise ProposalError("invalid_selector") from None
        identity = digest(hypothesis.model_dump(mode="json"))
        if identity in seen:
            raise ProposalError("duplicate_hypothesis")
        seen.add(identity)
    return proposal


def provider_schema():
    # Structured-output providers support different JSON Schema subsets.
    # Keep only the structural subset on the wire; all constraints remain
    # enforced locally by Pydantic and the exact-context validation above.
    omit = {"title", "minLength", "maxLength", "minItems", "maxItems", "pattern"}
    def prune(value):
        if isinstance(value, list):
            return [prune(item) for item in value]
        if isinstance(value, dict):
            if "const" in value:
                value = {**value, "enum": [value["const"]]}
                value.pop("const")
            return {key: prune(item) for key, item in value.items() if key not in omit}
        return value
    return prune(Proposal.model_json_schema())
