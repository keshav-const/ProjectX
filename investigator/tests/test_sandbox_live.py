"""Opt-in real candidate tests. Run ONLY on a disposable dedicated Linux worker.

Absent PROJECTX_LIVE_SANDBOX_IMAGE_ID genuinely skips the live tests. Never
treat mocked policy tests as live enforcement or these probes as an escape audit.
"""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from investigator.engine import investigate
from investigator.sandbox import DockerRunsc
from investigator.snapshot import build_snapshot
from investigator.tests.fixtures_offline import offline_fixture

IMAGE_ID = os.environ.get("PROJECTX_LIVE_SANDBOX_IMAGE_ID")


@unittest.skipUnless(IMAGE_ID, "live runsc worker/image not configured")
class LiveSandboxTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="projectx-live-fixture-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.git("init", "-q")
        self.git("config", "user.name", "ProjectX live fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.good = self.commit("def total(items): return sum(set(items))\n")
        self.bad = self.commit("def total(items): return sum(items)\n")
        self.snapshot = build_snapshot(self.repo, self.good, self.root / "source.tar")
        self.provider = DockerRunsc(IMAGE_ID)

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.repo), *args], text=True).strip()

    def commit(self, code):
        (self.repo / "billing.py").write_text(code)
        self.git("add", "billing.py")
        self.git("commit", "-qm", "synthetic fixture")
        return self.git("rev-parse", "HEAD")

    def execute(self, source, timeout=3, cancelled=None):
        return self.provider.execute(self.snapshot, source.encode(), "Probe.test_case", timeout, cancelled)

    def test_live_differential_fixture(self):
        witness = self.root / "witness.py"
        witness.write_text("import unittest\nfrom billing import total\nclass Probe(unittest.TestCase):\n"
                           "    def test_case(self): self.assertEqual(total([5,5]), 5)\n")
        result = investigate(self.repo, self.good, self.bad, witness, "Probe.test_case",
                             trust_local_code=True, sandbox_image_id=IMAGE_ID)
        self.assertEqual(result["verdict"], "reproduced", result["observations"])
        self.assertEqual(result["sandbox"]["validation"], "experimental_unverified")

    def test_live_isolated_node_differential(self):
        def commit_node(code):
            (self.repo / "billing.mts").write_text(code)
            self.git("add", "billing.mts")
            self.git("commit", "-qm", "synthetic Node fixture")
            return self.git("rev-parse", "HEAD")

        good = commit_node("export const total = (items: number[]) => [...new Set(items)].reduce((a,b)=>a+b,0);")
        bad = commit_node("export const total = (items: number[]) => items.reduce((a,b)=>a+b,0);")
        witness = self.root / "witness.mts"
        witness.write_text("import assert from 'node:assert/strict'; import {total} from './checkout/billing.mts'; export function test_case(){ assert.equal(total([5,5]),5); }")
        result = investigate(self.repo, good, bad, witness, "test_case", trust_local_code=True,
                             runtime_name="node-typescript", sandbox_image_id=IMAGE_ID)
        self.assertEqual(result["verdict"], "reproduced", result["observations"])
        self.assertEqual(result["sandbox"]["profile"], "docker-runsc-offline-node-v1")
        self.assertTrue(result["runtime"]["version"].startswith("v"))

    def test_live_host_sentinels_and_guest_profile(self):
        sentinel = self.root / "host-only-sentinel.txt"
        sentinel.write_text("synthetic sentinel; no sensitive data")
        source = f"""import os, resource, socket, unittest
from pathlib import Path
class Probe(unittest.TestCase):
    def test_case(self):
        self.assertEqual(os.getuid(), 65532)
        self.assertNotIn("PROJECTX_TEST_SENTINEL", os.environ)
        self.assertFalse(Path({str(sentinel)!r}).exists())
        self.assertFalse(Path("/var/run/docker.sock").exists())
        self.assertLessEqual({{name for _, name in socket.if_nameindex()}}, {{"lo"}})
        self.assertEqual(resource.getrlimit(resource.RLIMIT_NOFILE), (128,128))
        with self.assertRaises(OSError):
            Path("/projectx-root-probe").write_text("must not write")
        Path("/work/probe.txt").write_text("bounded guest fixture")
"""
        with patch.dict(os.environ, {"PROJECTX_TEST_SENTINEL": "synthetic-only"}):
            result = self.execute(source)
        self.assertEqual(result.status, "pass", result)

    def test_live_timeout_and_cleanup(self):
        result = self.execute("import time, unittest\nclass Probe(unittest.TestCase):\n"
                              "    def test_case(self): time.sleep(10)\n", timeout=0.2)
        self.assertEqual(result.status, "timeout", result)

    def test_live_output_budget_and_cleanup(self):
        result = self.execute("import os, unittest\nclass Probe(unittest.TestCase):\n"
                              "    def test_case(self):\n        while True: os.write(1, b'x' * 8192)\n")
        self.assertEqual(result.status, "error", result)
        self.assertIn("output_limit", result.detail)
        self.assertLessEqual(len(result.stdout), 12000)

    def test_live_node_with_verified_offline_dependency(self):
        cache = self.root / "cache"
        for name, data in offline_fixture(cache).items():
            (self.repo / name).write_bytes(data)
        (self.repo / "billing.mts").write_text("import {uniqueTotal} from 'projectx-fixture-math'; export const total = (items: number[]) => uniqueTotal(items);")
        self.git("add", "package.json", "package-lock.json", "billing.mts")
        self.git("commit", "-qm", "dependency fixture good")
        good = self.git("rev-parse", "HEAD")
        (self.repo / "billing.mts").write_text("import {uniqueTotal} from 'projectx-fixture-math'; export const total = (items: number[]) => uniqueTotal(items)+5;")
        self.git("add", "billing.mts")
        self.git("commit", "-qm", "dependency fixture regression")
        bad = self.git("rev-parse", "HEAD")
        witness = self.root / "dependency-witness.mts"
        witness.write_text("import assert from 'node:assert/strict'; import {total} from './checkout/billing.mts'; export function test_case(){ assert.equal(total([5,5]),5); }")
        result = investigate(self.repo, good, bad, witness, "test_case", trust_local_code=True,
                             runtime_name="node-typescript", sandbox_image_id=IMAGE_ID, dependency_cache=cache)
        self.assertEqual(result["verdict"], "reproduced", result["observations"])
        good_bundle = result["input_manifests"]["known_good"]["dependency_bundle"]
        bad_bundle = result["input_manifests"]["suspect"]["dependency_bundle"]
        self.assertEqual(good_bundle, bad_bundle)
        self.assertEqual(good_bundle["packages"][0]["name"], "projectx-fixture-math")
