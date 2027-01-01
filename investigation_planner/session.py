"""One local planning session; evidence-guided follow-up never executes code."""
from dataclasses import asdict
import time

from .context import PlanningContext
from .evidence import ReviewBinding, correlate
from .model import PlannerModel, PlanningBudget, PlanningOutcome, _plan_pass


class PlanningSession:
    """Share request, metered-token and wall budgets across initial/follow-up.

    At most one evidence-guided follow-up pass. Input is the direct trusted
    fixture engine report, not a browser upload or signed evidence. A new
    proposal is again unverified and needs a separate review. No auto execution.
    """
    def __init__(self, context: PlanningContext, provider: PlannerModel,
                 budget: PlanningBudget = PlanningBudget()):
        self.context, self.provider, self.budget = context, provider, budget
        self._deadline = None
        self._initial = None
        self._followed_up = False

    async def start(self) -> PlanningOutcome:
        if self._deadline is not None:
            raise ValueError("Planning session already started")
        self._deadline = time.monotonic()+self.budget.max_seconds
        self._initial = await _plan_pass(self.context,self.provider,self.budget,self._deadline)
        return self._initial

    async def follow_up(self, binding: ReviewBinding, report: dict) -> PlanningOutcome:
        initial = self._initial
        if (self._followed_up or initial is None or initial.status != "planned"
                or initial.proposal is None or initial.usage_unknown):
            raise ValueError("No eligible reviewed proposal for follow-up")
        proposal = initial.proposal
        if (binding.context_digest != self.context.sha256 or binding.proposal_digest != proposal.sha256
                or binding.known_good_commit != self.context.known_good_commit
                or binding.suspect_commit != self.context.suspect_commit
                or type(binding.hypothesis_index) is not int
                or not 0 <= binding.hypothesis_index < len(proposal.hypotheses)):
            raise ValueError("Evidence belongs to a different planning session")
        hypothesis = proposal.hypotheses[binding.hypothesis_index]
        if (binding.runtime != hypothesis.witness.runtime or binding.test_id != hypothesis.witness.test_id):
            raise ValueError("Evidence selector differs from the reviewed proposal")
        feedback = correlate(binding,report)
        self._followed_up = True

        def terminal(status):
            return PlanningOutcome(status,None,initial.attempts,initial.metered_tokens,
                                   initial.usage_unknown,initial.rejection_codes)

        # A reproduction is an observed behavior, not a proven root cause.
        # Stop proposing additional witnesses when the test reproduces it.
        if feedback.verdict == "reproduced":
            return terminal("evidence_reproduced")
        attempts = self.budget.max_attempts-initial.attempts
        tokens = self.budget.max_total_tokens-initial.metered_tokens
        seconds = self._deadline-time.monotonic()
        if attempts < 1 or tokens < 512 or seconds < .1:
            return terminal("budget_exhausted")
        remaining = PlanningBudget(attempts,tokens,self.budget.max_output_tokens,seconds)
        # Only fixed metadata, aggregate counts and the validated prior
        # hypothesis as untrusted data; never send raw observation logs.
        payload = {"observations":asdict(feedback),
                   "reviewed_hypothesis":hypothesis.model_dump(mode="json")}
        follow = await _plan_pass(self.context,self.provider,remaining,self._deadline,
                                  feedback=payload,previous_witness=hypothesis.witness)
        return PlanningOutcome(follow.status,follow.proposal,initial.attempts+follow.attempts,
                               initial.metered_tokens+follow.metered_tokens,
                               follow.usage_unknown,initial.rejection_codes+follow.rejection_codes)
