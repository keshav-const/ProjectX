"""Credential-free Phase 4 demo with only original, compiled-in trusted fixtures.

A scripted model response demonstrates planning policy, not live model quality.
There is no input path, arbitrary repository, supplied source, or generated
witness execution. Without explicit approval, stop before the engine.
"""
import argparse
from contextlib import contextmanager
import asyncio
from dataclasses import asdict
import json
import os
from pathlib import Path
import subprocess
import tempfile

from investigation_service.fixtures import PY_GOOD, PY_BAD, PY_WITNESS, TS_GOOD, TS_BAD, TS_WITNESS
from investigation_service.github_source import SourceFile, SourceSnapshot
from investigator.engine import investigate
from .context import build_context, digest
from .evidence import bind_review, correlate
from .model import ModelReply, plan

FIXTURES = {
    "payment-python": ("payments.py", PY_GOOD, PY_BAD, PY_WITNESS, "python-unittest", "PaymentTest.test_duplicate_payment", "witness.py"),
    "payment-typescript": ("payments.mts", TS_GOOD, TS_BAD, TS_WITNESS, "node-typescript", "test_duplicate_payment", "witness.mts"),
}


class FixtureReplay:
    """A synthetic model transport; no external requests or expenditures."""
    def __init__(self,context,runtime,test_id):
        self.context,self.runtime,self.test_id=context,runtime,test_id

    async def complete(self,messages,schema,max_output_tokens,timeout):
        good = next(s for s in self.context.spans if s.role=="known_good" and s.symbol=="total")
        bad = next(s for s in self.context.spans if s.role=="suspect" and s.symbol=="total")
        result = {
            "schema_version":"phase4-plan-1","context_digest":self.context.sha256,
            "hypotheses":[{
                "summary":"Duplicate payment records may be summed twice.",
                "explanation":"The baseline deduplicates by identifier while the suspect sums all entries.",
                "citation_ids":[good.id,bad.id],
                "witness":{"runtime":self.runtime,"test_id":self.test_id,
                           "target_citation_id":bad.id,"scenario":"Two identical records and one distinct record.",
                           "expected_known_good":"Total is 1000.",
                           "expected_suspect":"Total is 1500."}
            }],"abstention_reason":None,
        }
        # Synthetic units are solely for exercising the metering policy.
        return ModelReply(json.dumps(result),500,200)


@contextmanager
def fixture_repository(fixture):
    filename,good,bad,witness,runtime,test_id,witness_name = FIXTURES[fixture]
    with tempfile.TemporaryDirectory(prefix="projectx-phase4-fixture-") as folder:
        root=Path(folder);repo=root/"repo";repo.mkdir()
        home=root/"home";home.mkdir()
        env={
            "PATH":os.defpath,"HOME":str(home),"GIT_CONFIG_NOSYSTEM":"1","GIT_CONFIG_GLOBAL":"/dev/null",
            "GIT_AUTHOR_DATE":"2020-01-01T00:00:00Z","GIT_COMMITTER_DATE":"2020-01-01T00:00:00Z",
        }
        def git(*args):
            return subprocess.run(["git","-C",str(repo),*args],env=env,
                                  check=True,capture_output=True,timeout=15).stdout
        git("init","--quiet","--template=","--object-format=sha1")
        git("config","user.name","ProjectX synthetic fixture")
        git("config","user.email","fixture@example.invalid")
        def snapshot(code):
            (repo/filename).write_bytes(code.encode("utf-8"))
            git("add",filename);git("commit","-qm","Synthetic revision")
            commit=git("rev-parse","HEAD").decode().strip()
            tree=git("rev-parse","HEAD^{tree}").decode().strip()
            blob=git("rev-parse",f"HEAD:{filename}").decode().strip()
            contents=git("show",f"HEAD:{filename}").decode("utf-8")
            return SourceSnapshot("projectx/phase4-fixture",commit,tree,(SourceFile(filename,blob,contents),),0)
        context=build_context(snapshot(good),snapshot(bad),"Duplicate payment total records")
        yield context,repo,root/witness_name


def review_manifest(fixture,context,proposal):
    _,_,_,witness,runtime,selector,_ = FIXTURES[fixture]
    return {"fixture":fixture,"model_mode":"scripted_fixture_no_llm",
            "context":context.payload(),"proposal":proposal.model_dump(mode="json"),
            "hypothesis_index":0,"witness":witness,"runtime":runtime,"test_id":selector,
            "repeats":2,"timeout_seconds":15.0}


def run_demo(fixture="payment-python", *, approve_trusted_fixture=False, expected_digest=None):
    _,_,_,witness,runtime,test_id,_ = FIXTURES[fixture]
    with fixture_repository(fixture) as (context,repo,path):
        outcome=asyncio.run(plan(context,FixtureReplay(context,runtime,test_id)))
        if outcome.status!="planned" or outcome.proposal is None:
            raise RuntimeError("Trusted fixture planning did not produce a proposal")
        proposal=outcome.proposal
        summary={"fixture":fixture,"model_mode":"scripted_fixture_no_llm",
                 "context_digest":context.sha256,"proposal_digest":proposal.sha256,
                 "status":"awaiting_review","execution_mode":"not_executed"}
        if approve_trusted_fixture is not True:
            return summary
        # Only the exact compiled-in witness is written; no model text is ever
        # interpreted as code, a selector, a shell command, or a repository path.
        manifest=review_manifest(fixture,context,proposal)
        if expected_digest is not None and digest(manifest)!=expected_digest:
            raise ValueError("Fixture manifest changed before execution")
        witness_bytes=witness.encode("utf-8")
        binding=bind_review(context,proposal,0,witness_bytes,runtime,test_id,
                            approved=True,repeats=manifest["repeats"],timeout_seconds=manifest["timeout_seconds"])
        path.write_bytes(witness_bytes)
        report=investigate(repo,binding.known_good_commit,binding.suspect_commit,path,
                           test_id,repeats=binding.repeats,timeout=binding.timeout_seconds,
                           trust_local_code=True,runtime_name=runtime)
        feedback=correlate(binding,report)
        return {**summary,"status":"fixture_observed","execution_mode":report["execution_mode"],
                "feedback":asdict(feedback)}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture",choices=tuple(FIXTURES),default="payment-python")
    parser.add_argument("--approve-trusted-fixture",action="store_true",
                        help="Run only the repository-owned synthetic code and fixed witness")
    args=parser.parse_args()
    print(json.dumps(run_demo(args.fixture,approve_trusted_fixture=args.approve_trusted_fixture),indent=2))


if __name__=="__main__":
    main()
