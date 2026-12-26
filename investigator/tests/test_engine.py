import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from investigator.engine import Observation, classify, investigate
from investigator.sandbox import GuestResult, SandboxCleanupError
from investigator.sandbox_policy import SandboxPolicy


class VerdictTests(unittest.TestCase):
    def test_mixed_signatures_or_flaky_failures_are_inconclusive(self):
        good = [Observation("known_good", "a" * 40, i, "pass", 1) for i in (1, 2)]
        for second in (
            Observation("suspect", "b" * 40, 2, "assertion_failed", 1, "different"),
            Observation("suspect", "b" * 40, 2, "pass", 1),
            Observation("suspect", "b" * 40, 2, "timeout", 1),
        ):
            first = Observation("suspect", "b" * 40, 1, "assertion_failed", 1, "same")
            self.assertEqual(classify(good + [first, second], 2), "inconclusive")


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.repo = root / "fixture"
        self.repo.mkdir()
        self.witness = root / "witness.py"
        self.git("init", "-q")
        self.git("config", "user.name", "ProjectX test fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.good = self.commit(
            "def total(items):\n    return sum(dict.fromkeys(items))\n"
        )
        self.bad = self.commit("def total(items):\n    return sum(items)\n")
        self.other_good = self.commit(
            "# another implementation\ndef total(items):\n    return sum(set(items))\n"
        )
        self.broken = self.commit("raise RuntimeError('fixture import failure')\n")
        self.witness.write_text(
            "import unittest\nfrom billing import total\n"
            "class BillingTest(unittest.TestCase):\n"
            "    def test_duplicate_item(self):\n"
            "        self.assertEqual(total([5, 5]), 5)\n",
            encoding="utf-8",
        )

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.repo), *args],
                              check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, source):
        (self.repo / "billing.py").write_text(source, encoding="utf-8")
        self.git("add", "billing.py")
        self.git("commit", "-qm", "Fixture revision")
        return self.git("rev-parse", "HEAD")

    def run_case(self, suspect, **kwargs):
        return investigate(self.repo, self.good, suspect, self.witness,
                           "BillingTest.test_duplicate_item", trust_local_code=True, **kwargs)

    def test_differential_witness_produces_reproducible_evidence(self):
        # Dirty checkout must not affect commit-pinned snapshots.
        (self.repo / "billing.py").write_text("raise ValueError('dirty checkout')\n", encoding="utf-8")
        report = self.run_case(self.bad)
        self.assertEqual(report["verdict"], "reproduced")
        self.assertEqual(report["known_good_commit"], self.good)
        self.assertEqual(report["suspect_commit"], self.bad)
        manifests = report["input_manifests"]
        for role, sha in (("known_good", self.good), ("suspect", self.bad)):
            archive = subprocess.check_output(["git", "-C", str(self.repo), "archive", "--format=tar", sha])
            self.assertEqual(manifests[role]["archive_sha256"], hashlib.sha256(archive).hexdigest())
            self.assertEqual(manifests[role]["file_count"], 1)
        self.assertEqual(report["witness"]["sha256"], hashlib.sha256(self.witness.read_bytes()).hexdigest())
        self.assertEqual([o["status"] for o in report["observations"]],
                         ["pass", "assertion_failed", "pass", "assertion_failed"])
        failures = [o for o in report["observations"] if o["role"] == "suspect"]
        self.assertEqual(failures[0]["failure_signature"], failures[1]["failure_signature"])
        self.assertIn("10 != 5", failures[0]["detail"])
        self.assertIn("dirty checkout", (self.repo / "billing.py").read_text())

    def test_pass_on_both_commits_is_not_reproduced(self):
        self.assertEqual(self.run_case(self.other_good)["verdict"], "not_reproduced")

    def test_import_error_is_not_a_confirmed_defect(self):
        report = self.run_case(self.broken)
        self.assertEqual(report["verdict"], "inconclusive")
        self.assertTrue(any(o["status"] == "error" for o in report["observations"]))

    def test_timeout_is_inconclusive(self):
        self.witness.write_text(
            "import unittest, time\nclass BillingTest(unittest.TestCase):\n"
            "    def test_duplicate_item(self):\n        time.sleep(2)\n", encoding="utf-8")
        report = self.run_case(self.bad, timeout=0.2)
        self.assertEqual(report["verdict"], "inconclusive")
        self.assertTrue(all(o["status"] == "timeout" for o in report["observations"]))

    def test_output_limit_is_inconclusive(self):
        self.witness.write_text(
            "import os, unittest\nclass BillingTest(unittest.TestCase):\n"
            "    def test_duplicate_item(self):\n"
            "        while True: os.write(1, b'x' * 8192)\n",
            encoding="utf-8",
        )
        report = self.run_case(self.bad)
        self.assertEqual(report["verdict"], "inconclusive")
        self.assertTrue(all(o["status"] == "error" and "output_limit" in o["detail"]
                            and len(o["stdout"]) <= 12000 for o in report["observations"]))

    def test_cancelled_investigation_is_inconclusive(self):
        report = self.run_case(self.bad, cancelled=lambda: True)
        self.assertEqual(report["verdict"], "inconclusive")
        self.assertTrue(all(o["status"] == "error" and "cancelled" in o["detail"]
                            for o in report["observations"]))

    def test_never_executes_without_explicit_trust(self):
        with self.assertRaisesRegex(ValueError, "Explicit trust"):
            investigate(self.repo, self.good, self.bad, self.witness, "BillingTest.test_duplicate_item")

    def test_same_commit_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "same commit"):
            self.run_case(self.good)

    def test_candidate_differential_records_profile_without_host_fallback(self):
        image = "sha256:" + "a" * 64
        passed = GuestResult("pass", runtime_version="3.12.16")
        failed = GuestResult("assertion_failed", "b" * 64, runtime_version="3.12.16")
        with patch("investigator.engine.DockerRunsc") as constructor, patch("investigator.engine._observe") as local:
            provider = constructor.return_value
            provider.policy = SandboxPolicy(image)
            provider.execute.side_effect = [passed, failed, passed, failed]
            report = self.run_case(self.bad, sandbox_image_id=image)
            self.assertEqual(report["verdict"], "reproduced")
            self.assertEqual(report["execution_mode"], "experimental_docker_runsc")
            self.assertEqual(report["sandbox"]["image_id"], image)
            self.assertEqual(report["runtime"]["version"], "3.12.16")
            self.assertEqual(report["sandbox"]["validation"], "experimental_unverified")
            self.assertEqual(provider.execute.call_count, 4)
            local.assert_not_called()

    def test_candidate_version_drift_is_inconclusive_and_cleanup_stops_job(self):
        image = "sha256:" + "a" * 64
        with patch("investigator.engine.DockerRunsc") as constructor, patch("investigator.engine._observe") as local:
            provider = constructor.return_value
            provider.policy = SandboxPolicy(image)
            passed = GuestResult("pass", runtime_version="3.12.16")
            failed = GuestResult("assertion_failed", "b" * 64, runtime_version="3.13.1")
            provider.execute.side_effect = [passed, failed, passed, failed]
            report = self.run_case(self.bad, sandbox_image_id=image)
            self.assertEqual(report["verdict"], "inconclusive")
            self.assertEqual(report["observations"][1]["status"], "error")
            provider.execute.reset_mock()
            provider.execute.side_effect = SandboxCleanupError("quarantine")
            with self.assertRaises(SandboxCleanupError):
                self.run_case(self.bad, sandbox_image_id=image)
            self.assertEqual(provider.execute.call_count, 1)
            local.assert_not_called()

    def test_candidate_node_never_probes_or_runs_host_node(self):
        image = "sha256:" + "a" * 64
        witness = self.witness.with_suffix(".mts")
        witness.write_text("export function test_case() {}")
        with patch("investigator.engine.DockerRunsc") as constructor, patch("investigator.engine.local_runtime") as local_runtime:
            provider = constructor.return_value
            provider.policy = SandboxPolicy(image, "node-typescript")
            passed = GuestResult("pass", runtime_version="v24.24.0")
            failed = GuestResult("assertion_failed", "b" * 64, runtime_version="v24.24.0")
            provider.execute.side_effect = [passed, failed, passed, failed]
            report = investigate(self.repo, self.good, self.bad, witness, "test_case",
                                 trust_local_code=True, runtime_name="node-typescript", sandbox_image_id=image)
            constructor.assert_called_once_with(image, "node-typescript")
            local_runtime.assert_not_called()
            self.assertEqual(report["verdict"], "reproduced")
            self.assertEqual(report["runtime"], {"name": "node-typescript", "version": "v24.24.0"})
            self.assertEqual(report["sandbox"]["profile"], "docker-runsc-offline-node-v1")

    def test_cli_writes_report_and_refuses_overwrite(self):
        report_path = Path(self.temp.name) / "report.json"
        command = [sys.executable, "-m", "investigator", "--repo", str(self.repo),
                   "--known-good", self.good, "--suspect", self.bad,
                   "--witness", str(self.witness), "--test-id", "BillingTest.test_duplicate_item",
                   "--output", str(report_path), "--trust-local-code"]
        result = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(report_path.read_text())["verdict"], "reproduced")
        original = report_path.read_bytes()
        result = subprocess.run(command, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(report_path.read_bytes(), original)
