"""Exercise the actual guest bootstrap against synthetic trusted code only.

These temporary-directory tests are *not* Docker/OS containment tests.
"""
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest

from investigator.sandbox import make_payload, parse_guest
from investigator.snapshot import Snapshot, validate_archive
from investigator.offline import prepare_dependencies
from investigator.tests.fixtures_offline import offline_fixture


class GuestBootstrapTests(unittest.TestCase):
    def run_fixture(self, runtime, source_name, source, witness, selector, node=None, with_dependencies=False):
        with tempfile.TemporaryDirectory(prefix="projectx-bootstrap-fixture-") as folder:
            root = Path(folder)
            archive_path = root / "source.tar"
            files = {source_name: source}
            cache = root / "cache"
            if with_dependencies:
                files.update(offline_fixture(cache))
            with tarfile.open(archive_path, "w") as archive:
                for path, data in files.items():
                    member = tarfile.TarInfo(path)
                    member.size = len(data)
                    archive.addfile(member, io.BytesIO(data))
            snapshot = Snapshot(archive_path, validate_archive(archive_path))
            payload = io.BytesIO()
            bundle = prepare_dependencies(snapshot, cache, root / "dependencies.tar") if with_dependencies else None
            make_payload(snapshot, witness, payload, runtime, bundle)
            guest_root = root / "guest"
            guest_root.mkdir()
            # Production uses the fixed /work root and /usr/local/bin/node.
            code = ("import json,sys; from pathlib import Path; "
                    "from investigator.sandbox_guest import run_guest; "
                    "print(json.dumps(run_guest(Path(sys.argv[1]),sys.stdin.buffer,sys.argv[2],"
                    "sys.argv[3],3,sys.argv[4])))")
            proc = subprocess.run([sys.executable, "-c", code, str(guest_root), runtime, selector,
                                   node or "/nonexistent-node"], input=payload.getvalue(), capture_output=True,
                                  check=True, timeout=15)
            return parse_guest(proc.stdout.decode(), runtime)

    def test_python_assertion_and_node_layout(self):
        result = self.run_fixture("python-unittest", "billing.py", b"x=2",
                                  b"import unittest\nfrom billing import x\nclass T(unittest.TestCase):\n def test_case(self): self.assertEqual(x,1)\n", "T.test_case")
        self.assertEqual(result.status, "assertion_failed", result)

    @unittest.skipUnless(shutil.which("node"), "Node unavailable for trusted fixture")
    def test_native_node_assertion_and_pass(self):
        node = shutil.which("node")
        witness = b"import assert from 'node:assert/strict'; import {x} from './checkout/billing.mts'; export function test_case(){ assert.equal(x, 1); }"
        for source, expected in ((b"export const x: number = 1;", "pass"), (b"export const x: number = 2;", "assertion_failed")):
            result = self.run_fixture("node-typescript", "billing.mts", source, witness, "test_case", node)
            self.assertEqual(result.status, expected, result)
            self.assertTrue(result.runtime_version.startswith("v24.") or result.runtime_version.startswith("v25.") or result.runtime_version.startswith("v26."))

    def test_missing_guest_node_fails_without_fallback(self):
        result = self.run_fixture("node-typescript", "billing.mts", b"export const x=1;",
                                  b"export function test_case(){}", "test_case")
        self.assertEqual(result.status, "error")
        self.assertIsNone(result.runtime_version)

    @unittest.skipUnless(shutil.which("node"), "Node unavailable for trusted fixture")
    def test_actual_guest_bootstrap_resolves_verified_dependency(self):
        result = self.run_fixture(
            "node-typescript", "billing.mts",
            b"import {uniqueTotal} from 'projectx-fixture-math'; export const total = (items: number[]) => uniqueTotal(items);",
            b"import assert from 'node:assert/strict'; import {total} from './checkout/billing.mts'; export function test_case(){assert.equal(total([5,5]),5);}",
            "test_case", shutil.which("node"), with_dependencies=True)
        self.assertEqual(result.status, "pass", result)
