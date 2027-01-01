import asyncio
from dataclasses import replace
import json
import unittest
from investigator import SCHEMA_VERSION, RUNNER_VERSION
from investigation_planner.context import build_context
from investigation_planner.evidence import bind_review
from investigation_planner.model import ModelReply, PlanningBudget
from investigation_planner.session import PlanningSession
from investigation_planner.tests.test_context import pair
from investigation_planner.tests.test_model import Scripted
from investigation_planner.tests.test_proposal import proposed


def report_for(binding, reproduce=False):
    observations=[]
    for role,commit in (("known_good",binding.known_good_commit),("suspect",binding.suspect_commit)):
        for attempt in (1,2):
            fail=reproduce and role=="suspect"
            observations.append({"role":role,"commit":commit,"attempt":attempt,"duration_ms":1,
                                 "status":"assertion_failed" if fail else "pass",
                                 "failure_signature":"e"*64 if fail else None,"stdout":"SECRET_RAW_LOG"})
    return {"schema_version":SCHEMA_VERSION,"runner_version":RUNNER_VERSION,"execution_mode":"trusted_local_subprocess",
            "known_good_commit":binding.known_good_commit,"suspect_commit":binding.suspect_commit,
            "runtime":{"name":binding.runtime},"witness":{"sha256":binding.witness_sha256,"test_id":binding.test_id},
            "repeats":2,"timeout_seconds":15.0,"verdict":"reproduced" if reproduce else "not_reproduced",
            "observations":observations}


class SessionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.context=build_context(*pair(),"duplicate payment total")
        original=proposed(self.context)
        self.valid=json.dumps(original)
        original["hypotheses"][0]["witness"]["scenario"]="Repeat with different amounts for the duplicate identifier."
        self.revised=json.dumps(original)

    def bind(self,outcome):
        return bind_review(self.context,outcome.proposal,0,b"fixed test","python-unittest",
                           "PaymentTest.test_duplicate_payment",approved=True)

    async def test_followup_preserves_budget_and_uses_sanitized_feedback(self):
        model=Scripted([ModelReply(self.valid,100,50),ModelReply(self.revised,200,50)])
        session=PlanningSession(self.context,model)
        first=await session.start()
        binding=self.bind(first)
        follow=await session.follow_up(binding,report_for(binding))
        self.assertEqual((follow.status,follow.attempts,follow.metered_tokens),("planned",2,400))
        data=json.loads(model.calls[1][0][1]["content"])
        self.assertEqual(data["evidence_feedback"]["observations"]["verdict"],"not_reproduced")
        self.assertNotIn("SECRET_RAW_LOG",model.calls[1][0][1]["content"])
        self.assertNotEqual(first.proposal.sha256,follow.proposal.sha256)
        with self.assertRaises(ValueError):
            await session.follow_up(binding,report_for(binding))
        with self.assertRaises(ValueError):
            await session.start()

    async def test_reproduced_or_exhausted_budget_requires_no_more_calls(self):
        for reproduce,budget,status in [(True,PlanningBudget(),"evidence_reproduced"),
                                       (False,PlanningBudget(max_attempts=1),"budget_exhausted")]:
            model=Scripted([ModelReply(self.valid,100,50)])
            session=PlanningSession(self.context,model,budget)
            binding=self.bind(await session.start())
            follow=await session.follow_up(binding,report_for(binding,reproduce))
            self.assertEqual((follow.status,follow.attempts,len(model.calls)),(status,1,1))

    async def test_inconclusive_failure_is_not_treated_as_reproduction(self):
        model=Scripted([ModelReply(self.valid,100,50),ModelReply(self.revised,200,50)])
        session=PlanningSession(self.context,model)
        binding=self.bind(await session.start())
        report=report_for(binding)
        report["observations"][-1]["status"]="timeout"
        report["verdict"]="inconclusive"
        result=await session.follow_up(binding,report)
        self.assertEqual(result.status,"planned")
        data=json.loads(model.calls[1][0][1]["content"])
        self.assertEqual(data["evidence_feedback"]["observations"]["verdict"],"inconclusive")

    async def test_review_mismatch_expired_session_and_unchanged_witness(self):
        model=Scripted([ModelReply(self.valid,100,50),ModelReply(self.valid,100,50)])
        session=PlanningSession(self.context,model)
        binding=self.bind(await session.start())
        with self.assertRaises(ValueError):
            await session.follow_up(replace(binding,proposal_digest="0"*64),report_for(binding))
        result=await session.follow_up(binding,report_for(binding))
        self.assertEqual((result.status,result.rejection_codes),("invalid_proposal",("unchanged_witness",)))
        model=Scripted([ModelReply(self.valid,100,50)])
        session=PlanningSession(self.context,model,PlanningBudget(max_seconds=.5))
        binding=self.bind(await session.start())
        await asyncio.sleep(.52)
        result=await session.follow_up(binding,report_for(binding))
        self.assertEqual((result.status,len(model.calls)),("budget_exhausted",1))


if __name__=="__main__":
    unittest.main()
