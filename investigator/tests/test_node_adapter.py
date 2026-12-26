from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from investigator.engine import investigate
from investigator.runtime import local_runtime


@unittest.skipUnless(shutil.which("node"), "Node not installed")
class NodeAdapterTests(unittest.TestCase):
    def setUp(self):
        try:
            local_runtime("node-typescript")
        except ValueError as exc:
            self.skipTest(str(exc))
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.repo = root / "repo"
        self.repo.mkdir()
        self.witness = root / "outside.mts"
        self.git("init", "-q")
        self.git("config", "user.name", "ProjectX fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.good = self.commit("export const total = (items: number[]): number => [...new Set(items)].reduce((a,b)=>a+b,0);")
        self.bad = self.commit("export const total = (items: number[]): number => items.reduce((a,b)=>a+b,0);")
        self.broken = self.commit("throw new Error('setup failed'); export const total = () => 0;")
        self.witness.write_text(
            "import assert from 'node:assert/strict';\n"
            "import { total } from './checkout/billing.mts';\n"
            "export async function test_duplicate() { assert.equal(total([5,5]), 5); }\n"
            "export function test_unselected() { throw new Error('must not run'); }\n"
        )

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.repo), *args], text=True).strip()

    def commit(self, source):
        (self.repo / "billing.mts").write_text(source)
        self.git("add", "billing.mts")
        self.git("commit", "-qm", "fixture")
        return self.git("rev-parse", "HEAD")

    def run_case(self, suspect, test_id="test_duplicate", **kwargs):
        return investigate(self.repo, self.good, suspect, self.witness, test_id,
                           runtime_name="node-typescript", trust_local_code=True, **kwargs)

    def test_native_type_stripping_differential_and_async_witness(self):
        report = self.run_case(self.bad)
        self.assertEqual(report["runtime"]["name"], "node-typescript")
        self.assertEqual(report["schema_version"], "1.1")
        self.assertEqual(report["verdict"], "reproduced")
        self.assertEqual([o["status"] for o in report["observations"]],
                         ["pass", "assertion_failed", "pass", "assertion_failed"])

    def test_import_failure_and_missing_export_are_inconclusive(self):
        self.assertEqual(self.run_case(self.broken)["verdict"], "inconclusive")
        self.assertEqual(self.run_case(self.bad, "test_missing")["verdict"], "inconclusive")

    def test_top_level_assertion_failure_is_not_a_witness_failure(self):
        self.witness.write_text(
            "import assert from 'node:assert/strict';\n"
            "import { total } from './checkout/billing.mts';\n"
            "assert.equal(total([5,5]), 5);\nexport function test_duplicate() {}\n"
        )
        self.assertEqual(self.run_case(self.bad)["verdict"], "inconclusive")

    def test_invalid_test_selector_rejected(self):
        with self.assertRaisesRegex(ValueError, "test ID"):
            self.run_case(self.bad, "test_*")
