"""Review binding and deterministic correlation of an in-process runner report.

A binding is local metadata, not an authorization token or signed attestation.
No function in this module executes a witness or approves arbitrary code.
"""
from dataclasses import asdict, dataclass
import hashlib
import re

from investigator import SCHEMA_VERSION, RUNNER_VERSION
from investigator.engine import Observation, classify, MAX_WITNESS_BYTES
from .context import PlanningContext, digest
from .proposal import Proposal, validate_proposal

SIGNATURE = re.compile(r"[a-f0-9]{64}")
STATUSES = ("pass", "assertion_failed", "error", "timeout")


@dataclass(frozen=True)
class ReviewBinding:
    context_digest: str
    proposal_digest: str
    hypothesis_index: int
    known_good_commit: str
    suspect_commit: str
    runtime: str
    test_id: str
    witness_sha256: str
    repeats: int
    timeout_seconds: float

    @property
    def sha256(self):
        return digest(asdict(self))


@dataclass(frozen=True)
class RoleCounts:
    role: str
    passed: int
    assertion_failed: int
    error: int
    timeout: int


@dataclass(frozen=True)
class EvidenceFeedback:
    context_digest: str
    proposal_digest: str
    review_digest: str
    report_digest: str
    verdict: str
    counts: tuple[RoleCounts, ...]


def bind_review(context: PlanningContext, proposal: Proposal, hypothesis_index: int,
                witness: bytes, runtime: str, test_id: str, *, approved=False,
                repeats=2, timeout_seconds=15.0) -> ReviewBinding:
    if approved is not True:
        raise ValueError("Explicit review approval required")
    checked = validate_proposal(proposal.model_dump_json(), context)
    if type(hypothesis_index) is not int or not 0 <= hypothesis_index < len(checked.hypotheses):
        raise ValueError("Invalid reviewed hypothesis")
    spec = checked.hypotheses[hypothesis_index].witness
    if runtime != spec.runtime or test_id != spec.test_id:
        raise ValueError("Reviewed witness selector mismatch")
    if not isinstance(witness,bytes) or not 0 < len(witness) <= MAX_WITNESS_BYTES:
        raise ValueError("Invalid reviewed witness bytes")
    if (type(repeats) is not int or not 2 <= repeats <= 5 or
            type(timeout_seconds) not in (int,float) or not .1 <= timeout_seconds <= 120):
        raise ValueError("Invalid execution policy")
    return ReviewBinding(context.sha256, checked.sha256, hypothesis_index,
                         context.known_good_commit, context.suspect_commit, runtime,
                         test_id, hashlib.sha256(witness).hexdigest(), repeats, float(timeout_seconds))


def correlate(binding: ReviewBinding, report: dict) -> EvidenceFeedback:
    """Validate matching report identity/observation set and recompute verdict.

    Intended for reports returned directly by the trusted fixture engine. A
    caller can fabricate a JSON report; this does not authenticate its origin.
    """
    try:
        if (report["schema_version"] != SCHEMA_VERSION
                or report["runner_version"] != RUNNER_VERSION
                or report["execution_mode"] != "trusted_local_subprocess"
                or report["known_good_commit"] != binding.known_good_commit
                or report["suspect_commit"] != binding.suspect_commit
                or report["runtime"]["name"] != binding.runtime
                or report["witness"]["sha256"] != binding.witness_sha256
                or report["witness"]["test_id"] != binding.test_id
                or type(report["repeats"]) is not int or report["repeats"] != binding.repeats
                or type(report["timeout_seconds"]) not in (int, float)
                or report["timeout_seconds"] != binding.timeout_seconds):
            raise ValueError()
        expected = {"known_good": binding.known_good_commit, "suspect": binding.suspect_commit}
        raw = report["observations"]
        if not isinstance(raw,list) or len(raw) != 2*binding.repeats:
            raise ValueError()
        observed = []
        seen = set()
        for item in raw:
            role, commit, attempt, status = (item[k] for k in ("role","commit","attempt","status"))
            signature, duration = item["failure_signature"], item["duration_ms"]
            if (role not in expected or expected[role] != commit or type(attempt) is not int
                    or not 1 <= attempt <= binding.repeats or (role,attempt) in seen
                    or status not in STATUSES or type(duration) is not int or duration < 0
                    or (status == "assertion_failed" and (
                        not isinstance(signature,str) or not SIGNATURE.fullmatch(signature)))
                    or (status != "assertion_failed" and signature is not None)):
                raise ValueError()
            seen.add((role,attempt))
            observed.append(Observation(role,commit,attempt,status,duration,signature))
        verdict = classify(observed,binding.repeats)
        if report["verdict"] != verdict:
            raise ValueError()
        counts = []
        for role in ("known_good","suspect"):
            statuses = [o.status for o in observed if o.role == role]
            counts.append(RoleCounts(role, *(statuses.count(s) for s in STATUSES)))
        return EvidenceFeedback(binding.context_digest,binding.proposal_digest,binding.sha256,
                                digest(report),verdict,tuple(counts))
    except (KeyError, TypeError, ValueError, AttributeError, RecursionError):
        raise ValueError("Report does not match the reviewed evidence contract") from None
