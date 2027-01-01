import copy
import json
import unittest
from investigation_planner.context import build_context
from investigation_planner.proposal import ProposalError, provider_schema, validate_proposal
from investigation_planner.tests.test_context import pair, source


def proposed(context):
    good, bad = context.spans[0], context.spans[-1]
    return {
        "schema_version": "phase4-plan-1", "context_digest": context.sha256,
        "hypotheses": [{
            "summary": "Duplicate record is counted twice",
            "explanation": "The suspect implementation sums all records rather than deduplicating by identifier.",
            "citation_ids": [good.id, bad.id],
            "witness": {
                "runtime": "python-unittest", "test_id": "PaymentTest.test_duplicate_payment",
                "target_citation_id": bad.id,
                "scenario": "Three entries, two have the same identifier and amount.",
                "expected_known_good": "The duplicate contributes only once.",
                "expected_suspect": "The duplicate contributes twice."
            }
        }],
        "abstention_reason": None,
    }


class ProposalTests(unittest.TestCase):
    def setUp(self):
        self.context = build_context(*pair(), "duplicate payment total")
        self.data = proposed(self.context)

    def parse(self, data):
        return validate_proposal(json.dumps(data), self.context)

    def reject(self, code, modify):
        mutated = copy.deepcopy(self.data)
        modify(mutated)
        with self.assertRaises(ProposalError) as caught:
            self.parse(mutated)
        self.assertEqual(caught.exception.code, code)

    def test_valid_spec_has_no_verdict_or_executable_source(self):
        plan = self.parse(self.data)
        self.assertEqual(plan.sha256, self.parse(self.data).sha256)
        self.assertEqual(plan.hypotheses[0].witness.test_id, "PaymentTest.test_duplicate_payment")
        self.assertNotIn("verdict", plan.model_dump())
        self.reject("invalid_schema", lambda d: d.update(verdict="reproduced"))
        self.reject("invalid_schema", lambda d: d["hypotheses"][0]["witness"].update(command="shell"))

    def test_bad_context_fabricated_citation_and_wrong_target(self):
        self.reject("context_mismatch", lambda d: d.update(context_digest="0"*64))
        self.reject("invalid_citation", lambda d: d["hypotheses"][0].update(citation_ids=["0"*64,self.context.spans[0].id]))
        self.reject("invalid_target", lambda d: d["hypotheses"][0]["witness"].update(target_citation_id=self.context.spans[0].id))
        self.reject("invalid_citation", lambda d: d["hypotheses"][0].update(citation_ids=[self.context.spans[0].id]*2))
        self.reject("runtime_mismatch", lambda d: d["hypotheses"][0]["witness"].update(runtime="node-typescript"))
        self.reject("invalid_selector", lambda d: d["hypotheses"][0]["witness"].update(test_id="x; execute shell"))

    def test_one_sided_citations_are_not_differential_evidence(self):
        context = build_context(*pair([source("payment.py", "def total(): return 1\ndef payment(): return 2\n")]),"payment total")
        data = proposed(context)
        data["hypotheses"][0]["citation_ids"] = [s.id for s in context.spans if s.role == "suspect"]
        with self.assertRaises(ProposalError) as caught:
            validate_proposal(json.dumps(data), context)
        self.assertEqual(caught.exception.code, "missing_revision")

    def test_abstention_and_duplicates(self):
        self.reject("invalid_abstention", lambda d: d.update(abstention_reason="Not sure"))
        self.reject("invalid_abstention", lambda d: d.update(hypotheses=[]))
        self.reject("duplicate_hypothesis", lambda d: d["hypotheses"].append(copy.deepcopy(d["hypotheses"][0])))
        abstain = self.parse({**self.data,"hypotheses":[],"abstention_reason":"Insufficient context"})
        self.assertEqual(abstain.hypotheses, ())

    def test_raw_json_duplication_and_budget(self):
        for raw,code in [('{"x":1,"x":2}',"duplicate_json_key"),('{"x":NaN}',"invalid_json_constant"),
                         ("x"*16385,"output_budget"),("not json","invalid_schema")]:
            with self.subTest(code=code), self.assertRaises(ProposalError) as caught:
                validate_proposal(raw,self.context)
            self.assertEqual(caught.exception.code, code)

    def test_provider_structural_schema_does_not_allow_extra_fields(self):
        schema = provider_schema()
        self.assertFalse(schema["additionalProperties"])
        self.assertFalse(schema["$defs"]["WitnessSpec"]["additionalProperties"])
        self.assertEqual(schema["properties"]["schema_version"]["enum"], ["phase4-plan-1"])
        self.assertNotIn("verdict", schema["properties"])


if __name__ == "__main__":
    unittest.main()
