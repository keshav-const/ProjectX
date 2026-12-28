"""Repository and witness bytes are compiled-in, not remote request inputs."""
from pathlib import Path
import os
import subprocess
import tempfile

from investigator.engine import investigate
from investigator.sandbox import SandboxError
from .contracts import JobRequest

PY_GOOD="def total(records):\n    return sum(dict(records).values())\n"
PY_BAD="def total(records):\n    return sum(amount for _, amount in records)\n"
PY_WITNESS="""import unittest
from payments import total
class PaymentTest(unittest.TestCase):
    def test_duplicate_payment(self):
        self.assertEqual(total([("a",500),("a",500),("b",500)]),1000)
"""
TS_GOOD="export function total(records: [string, number][]) { return [...new Map(records).values()].reduce((a,b)=>a+b,0); }\n"
TS_BAD="export function total(records: [string, number][]) { return records.reduce((a,r)=>a+r[1],0); }\n"
TS_WITNESS="""import assert from 'node:assert/strict';
import { total } from './checkout/payments.mts';
export function test_duplicate_payment() { assert.equal(total([['a',500],['a',500],['b',500]]),1000); }
"""

def execute_fixture(request: JobRequest,cancelled,*,sandbox_image_id=None,sandbox_state_dir=None):
    with tempfile.TemporaryDirectory(prefix="projectx-service-fixture-") as folder:
        root=Path(folder); repo=root/"repo";repo.mkdir()
        home=root/"home";home.mkdir()
        env={"PATH":os.defpath,"HOME":str(home),"GIT_CONFIG_NOSYSTEM":"1","GIT_CONFIG_GLOBAL":"/dev/null"}
        def git(*args):
            return subprocess.run(["git","-C",str(repo),*args],env=env,check=True,capture_output=True,text=True,timeout=15).stdout.strip()
        git("init","--quiet","--template=")
        git("config","user.name","ProjectX synthetic fixture")
        git("config","user.email","fixture@example.invalid")
        if request.fixture=="payment-python":
            filename,witness_name,good,bad,witness,runtime,test_id=("payments.py","witness.py",PY_GOOD,PY_BAD,PY_WITNESS,"python-unittest","PaymentTest.test_duplicate_payment")
        elif request.fixture=="payment-typescript":
            filename,witness_name,good,bad,witness,runtime,test_id=("payments.mts","witness.mts",TS_GOOD,TS_BAD,TS_WITNESS,"node-typescript","test_duplicate_payment")
        else: raise ValueError("Unsupported trusted fixture")
        def commit(source):
            (repo/filename).write_text(source,encoding="utf-8")
            git("add",filename);git("commit","-qm","Synthetic revision")
            return git("rev-parse","HEAD")
        baseline,suspect=commit(good),commit(bad)
        path=root/witness_name;path.write_text(witness,encoding="utf-8")
        try:
            return investigate(repo,baseline,suspect,path,test_id,repeats=request.repeats,
                               timeout=request.timeout_seconds,trust_local_code=True,runtime_name=runtime,cancelled=cancelled,
                               sandbox_image_id=sandbox_image_id,sandbox_state_dir=sandbox_state_dir)
        except (ValueError,OSError,subprocess.SubprocessError) as exc:
            # The provider can refuse a changed daemon/image configuration
            # with ValueError. An explicitly isolated worker must stop.
            if sandbox_image_id is not None:raise SandboxError("Isolated fixture preflight or execution failed") from exc
            raise
