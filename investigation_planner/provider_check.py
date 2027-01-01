"""Opt-in, one-request model check on a repository-owned synthetic example."""
import argparse
import asyncio
import json

from .demo import FIXTURES, fixture_repository
from .model import PlanningBudget, plan
from .openai_provider import configured_openai


async def check(fixture, *, consent=False, provider_factory=configured_openai):
    if consent is not True:
        raise ValueError("Explicit synthetic source consent required")
    with fixture_repository(fixture) as (context, _, _):
        async with provider_factory(permit_source_egress=True) as provider:
            result = await plan(context,provider,PlanningBudget(max_attempts=1))
    hypotheses = result.proposal.hypotheses if result.proposal else ()
    expected = FIXTURES[fixture][4]
    targets = {span.id for span in context.spans if span.role=="suspect" and span.symbol=="total"}
    matched = any(h.witness.runtime==expected and h.witness.target_citation_id in targets
                  for h in hypotheses)
    return {"fixture":fixture,"status":result.status,"requests":result.attempts,
            "reported_tokens":result.metered_tokens,"usage_unknown":result.usage_unknown,
            "rejections":result.rejection_codes,"hypotheses":len(hypotheses),
            "expected_target_found":matched,"execution":"disabled"}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture",choices=tuple(FIXTURES),required=True)
    parser.add_argument("--allow-synthetic-source",action="store_true",required=True)
    args=parser.parse_args()
    try:
        summary=asyncio.run(check(args.fixture,consent=args.allow_synthetic_source))
    except Exception:
        print("Provider check unavailable. Verify private configuration and fixture dependencies.")
        return 2
    print(json.dumps(summary,sort_keys=True))
    return 0 if summary["status"]=="planned" and summary["expected_target_found"] else 1


if __name__=="__main__":
    raise SystemExit(main())
