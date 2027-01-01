from contextlib import asynccontextmanager
import json
import unittest
from investigation_planner.demo import FixtureReplay, fixture_repository, FIXTURES
from investigation_planner.provider_check import check
from investigation_planner.model import ModelReply


class ProviderCheckTests(unittest.IsolatedAsyncioTestCase):
    async def test_opt_in_and_one_call(self):
        calls=[]
        class Invalid:
            async def complete(self,*args):
                calls.append(args)
                return ModelReply("private malformed response",101,12)

        @asynccontextmanager
        async def fake(*,permit_source_egress):
            self.assertTrue(permit_source_egress)
            yield Invalid()

        with self.assertRaises(ValueError):
            await check("payment-python",provider_factory=fake)
        self.assertEqual(calls,[])
        summary=await check("payment-python",consent=True,provider_factory=fake)
        self.assertEqual(len(calls),1)
        self.assertEqual(summary["reported_tokens"],113)
        self.assertEqual(summary["status"],"invalid_proposal")
        self.assertNotIn("private",json.dumps(summary))

    async def test_aggregate_target_check(self):
        fixture="payment-python"
        @asynccontextmanager
        async def fake(**kwargs):
            with fixture_repository(fixture) as (context,_,_):
                yield FixtureReplay(context,*FIXTURES[fixture][4:6])
        summary=await check(fixture,consent=True,provider_factory=fake)
        self.assertTrue(summary["expected_target_found"])
        self.assertEqual(summary["execution"],"disabled")
        self.assertNotIn("source",json.dumps(summary))
