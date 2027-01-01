import copy
import json
import unittest
from investigator import SCHEMA_VERSION, RUNNER_VERSION
from investigation_planner.context import build_context
from investigation_planner.demo import run_demo
from investigation_planner.evidence import bind_review, correlate
from investigation_planner.proposal import validate_proposal
from investigation_planner.tests.test_context import pair
from investigation_planner.tests.test_proposal import proposed


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.context=build_context(*pair(),"duplicate payment total")
        self.plan=validate_proposal(json.dumps(proposed(self.context)),self.context)
        self.selector="PaymentTest.test_duplicate_payment"
        self.binding=bind_review(self.context,self.plan,0,b"trusted witness",
                                 "python-unittest",self.selector,approved=True)

    def report(self):
        b=self.binding
        observations=[]
        for role,commit,status in [
            ("known_good",b.known_good_commit,"pass"),("suspect",b.suspect_commit,"assertion_failed")
        ]:
            for i in (1,2):
                observations.append({"role":role,"commit":commit,"attempt":i,"status":status,
                    "duration_ms":1,"failure_signature":"a"*64 if status=="assertion_failed" else None,
                    "stdout":"never forward this log to the model"})
        return {"schema_version":SCHEMA_VERSION,"runner_version":RUNNER_VERSION,"execution_mode":"trusted_local_subprocess",
                "known_good_commit":b.known_good_commit,"suspect_commit":b.suspect_commit,
                "runtime":{"name":b.runtime},"witness":{"sha256":b.witness_sha256,"test_id":b.test_id},
                "repeats":2,"timeout_seconds":15.0,"verdict":"reproduced","observations":observations}

    def test_review_is_explicit_and_binds_exact_selector(self):
        for approved,selector in [(False,self.selector),(True,"PaymentTest.test_wrong")]:
            with self.assertRaises(ValueError):
                bind_review(self.context,self.plan,0,b"trusted witness","python-unittest",selector,approved=approved)
        changed=bind_review(self.context,self.plan,0,b"other witness","python-unittest",self.selector,approved=True)
        self.assertNotEqual(changed.sha256,self.binding.sha256)

    def test_evidence_observation_verdict_is_recomputed(self):
        report=self.report()
        feedback=correlate(self.binding,report)
        self.assertEqual(feedback.verdict,"reproduced")
        self.assertEqual(feedback.counts[0].passed,2)
        self.assertEqual(feedback.counts[1].assertion_failed,2)
        self.assertNotIn("never forward",str(feedback))
        for change in [
            lambda r:r.update(verdict="not_reproduced"),
            lambda r:r.update(execution_mode="experimental_docker_runsc"),
            lambda r:r.update(suspect_commit="e"*40),
            lambda r:r["witness"].update(sha256="0"*64),
            lambda r:r["observations"][2].update(commit=self.binding.known_good_commit),
            lambda r:r["observations"][3].update(attempt=1),
            lambda r:r["observations"][3].update(failure_signature="invalid"),
        ]:
            mutated=copy.deepcopy(report);change(mutated)
            with self.assertRaises(ValueError):
                correlate(self.binding,mutated)
        report["observations"][3].update(status="timeout",failure_signature=None)
        report["verdict"]="inconclusive"
        self.assertEqual(correlate(self.binding,report).verdict,"inconclusive")

    def test_real_fixture_runs_only_after_explicit_approval(self):
        unapproved=run_demo("payment-python")
        self.assertEqual(unapproved["execution_mode"],"not_executed")
        self.assertNotIn("feedback",unapproved)
        for fixture in ("payment-python","payment-typescript"):
            with self.subTest(fixture=fixture):
                result=run_demo(fixture,approve_trusted_fixture=True)
                self.assertEqual(result["model_mode"],"scripted_fixture_no_llm")
                self.assertEqual(result["execution_mode"],"trusted_local_subprocess")
                self.assertEqual(result["feedback"]["verdict"],"reproduced")
                self.assertEqual(result["feedback"]["counts"][0]["passed"],2)
                self.assertEqual(result["feedback"]["counts"][1]["assertion_failed"],2)


if __name__=="__main__":
    unittest.main()
