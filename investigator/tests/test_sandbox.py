import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from investigator.process import ProcessOutcome
from investigator.sandbox import DockerRunsc, GuestResult, SandboxCleanupError, SandboxError, make_payload, parse_guest
from investigator.snapshot import Snapshot, validate_archive

IMAGE = "sha256:" + "a" * 64
DAEMON = {"ID": "dedicated-fixture-daemon", "OSType": "linux", "Runtimes": {"runsc": {}},
          "MemoryLimit": True, "SwapLimit": True, "CpuCfsQuota": True, "PidsLimit": True}
GUEST = {"status": "pass", "failure_signature": None, "detail": "", "stdout": "test", "stderr": "", "runtime_version": "3.12.16"}


def response(value="", code=0, reason="completed"):
    output = json.dumps(value) if isinstance(value, dict) else value
    return ProcessOutcome(reason, code, output, "", len(output))


class FakeDocker:
    def __init__(self, *, start=None, cleanup=False, create=None, state=None, daemon=None):
        self.calls = []
        self.start = start if start is not None else response(GUEST)
        self.create = create if create is not None else response("c" * 64)
        self.state = state if state is not None else response({"Running": False, "ExitCode": 0, "OOMKilled": False})
        self.cleanup = cleanup
        self.daemon = daemon if daemon is not None else DAEMON
        self.input = None
        self.container_name = None
        self.container_id = "c" * 64

    def __call__(self, command, **kwargs):
        args = command[5:]
        self.calls.append(args)
        assert command[1:3] == ["--host", "unix:///var/run/docker.sock"]
        assert set(kwargs["env"]) == {"PATH", "HOME", "LANG"}
        if args[0] == "info":
            return response(self.daemon)
        if args[:2] == ["image", "inspect"]:
            return response({"Id": IMAGE, "Os": "linux", "Config": {"Volumes": None}})
        if args[:2] == ["container", "create"]:
            self.container_name = args[args.index("--name") + 1]
            return self.create
        if args[:2] == ["container", "start"]:
            self.input = kwargs["stdin"].read()
            return self.start
        if args[:2] == ["container", "inspect"]:
            return self.state
        if args[:2] == ["container", "rm"]:
            assert args[-1] == self.container_id
            if not self.cleanup:
                self.container_name = None
            return response()
        if args[:2] == ["container", "ls"]:
            return response(f"{self.container_name} {self.container_id}" if self.container_name else "")
        raise AssertionError(args[:2])


class SandboxTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "source.tar"
        with tarfile.open(path, "w") as archive:
            member = tarfile.TarInfo("billing.py")
            member.size = 3
            archive.addfile(member, io.BytesIO(b"x=1"))
        self.snapshot = Snapshot(path, validate_archive(path))
        self.state_dir = Path(tmp.name) / "worker"

    def execute(self, fake):
        with patch("investigator.sandbox.platform.system", return_value="Linux"):
            return DockerRunsc(IMAGE, state_dir=self.state_dir, _runner=fake, _docker="/fake/docker").execute(
                self.snapshot, b"import unittest", "Test.test_case", 1)

    def test_payload_contains_only_four_fixed_members(self):
        target = io.BytesIO()
        make_payload(self.snapshot, b"witness", target)
        with tarfile.open(fileobj=target) as archive:
            self.assertEqual(set(archive.getnames()), {"source.tar", "witness.py", "harness.py", "process.py"})
            self.assertEqual(archive.extractfile("source.tar").read(), self.snapshot.path.read_bytes())
            self.assertTrue(all(member.isfile() and member.uid == 0 and not member.uname for member in archive))

    def test_success_inspects_state_and_verifies_cleanup(self):
        fake = FakeDocker()
        result = self.execute(fake)
        self.assertEqual(result.status, "pass")
        self.assertEqual(result.runtime_version, "3.12.16")
        self.assertIsNotNone(fake.input)
        self.assertEqual([args[:2] for args in fake.calls],
                         [["info", "--format"], ["image", "inspect"], ["container", "create"],
                          ["container", "start"], ["container", "inspect"], ["container", "ls"], ["container", "rm"], ["container", "ls"]])
        name = fake.calls[2][fake.calls[2].index("--name") + 1]
        self.assertTrue(name.startswith("projectx-investigation-"))
        self.assertEqual(fake.calls[-2][-1], fake.container_id)
        self.assertFalse((self.state_dir / "pending.json").exists())

    def test_timeout_cancellation_and_output_limit_still_clean_up(self):
        for fake, status in (
            (FakeDocker(start=response(reason="timeout")), "timeout"),
            (FakeDocker(start=response(reason="cancelled")), "error"),
            (FakeDocker(start=response(reason="output_limit")), "error"),
        ):
            with self.subTest(status=status):
                self.assertEqual(self.execute(fake).status, status)
                self.assertEqual(fake.calls[-2][:2], ["container", "rm"])
                self.assertEqual(fake.calls[-1][:2], ["container", "ls"])

    def test_cleanup_failure_overrides_success(self):
        with self.assertRaises(SandboxCleanupError):
            self.execute(FakeDocker(cleanup=True))

    def test_daemon_preflight_failure_never_creates_or_falls_back(self):
        fake = FakeDocker(daemon={**DAEMON, "Runtimes": {"runc": {}}})
        with self.assertRaises(ValueError):
            self.execute(fake)
        self.assertEqual(len(fake.calls), 1)

    def test_oom_state_overrides_valid_looking_guest_result(self):
        fake = FakeDocker(state=response({"Running": False, "ExitCode": 0, "OOMKilled": True}))
        self.assertEqual(self.execute(fake).status, "error")

    def test_missing_docker_fails_without_execution(self):
        with patch("investigator.sandbox.platform.system", return_value="Linux"), patch("investigator.sandbox.shutil.which", return_value=None):
            with self.assertRaisesRegex(SandboxError, "no fallback"):
                DockerRunsc(IMAGE)

    def test_invalid_guest_protocol_has_no_assertion_evidence(self):
        for value in ("", "[]", json.dumps({**GUEST, "status": "assertion_failed"}),
                      json.dumps({**GUEST, "status": "pass", "failure_signature": "a" * 64}),
                      json.dumps({**GUEST, "runtime_version": "2.7.0"}),
                      json.dumps({**GUEST, "stdout": "x" * 12001})):
            with self.subTest(value=value[:80]):
                self.assertEqual(parse_guest(value), GuestResult("error", detail="Missing or malformed guest result"))

    def test_node_payload_and_guest_version_are_runtime_specific(self):
        target = io.BytesIO()
        make_payload(self.snapshot, b"export function test_case() {}", target, "node-typescript")
        with tarfile.open(fileobj=target) as archive:
            self.assertEqual(set(archive.getnames()), {"source.tar", "witness.mts", "harness-node.mjs", "process.py"})
        node = {**GUEST, "runtime_version": "v24.24.0"}
        self.assertEqual(parse_guest(json.dumps(node), "node-typescript").status, "pass")
        self.assertEqual(parse_guest(json.dumps(node), "python-unittest").status, "error")
        self.assertEqual(parse_guest(json.dumps({**node, "runtime_version": "v23.5.0"}), "node-typescript").status, "error")
        self.assertEqual(parse_guest(json.dumps({**node, "status": "error", "runtime_version": None}), "node-typescript").status, "error")

    def test_ambiguous_creation_persists_quarantine_until_reconciled(self):
        fake = FakeDocker(create=response(reason="timeout"))
        with self.assertRaisesRegex(SandboxCleanupError, "Ambiguous"):
            self.execute(fake)
        self.assertTrue((self.state_dir / "pending.json").is_file())
        calls = len(fake.calls)
        with self.assertRaisesRegex(SandboxCleanupError, "Pending"):
            self.execute(fake)
        self.assertEqual(len(fake.calls), calls)
        with patch("investigator.sandbox.platform.system", return_value="Linux"):
            provider = DockerRunsc(IMAGE, state_dir=self.state_dir, _runner=fake, _docker="/fake/docker")
            self.assertEqual(provider.reconcile()["status"], "pending")
            self.assertTrue((self.state_dir / "pending.json").is_file())
            with self.assertRaises(SandboxCleanupError):
                provider.reconcile(apply=True)
            self.assertEqual(provider.reconcile(apply=True, confirm_daemon_quiescent=True)["status"], "reconciled")
        self.assertFalse((self.state_dir / "pending.json").exists())

    def test_failed_or_malformed_creation_retains_pending_record(self):
        for creation in (response("daemon error", code=1), response("malformed ID")):
            with self.subTest(creation=creation):
                fake = FakeDocker(create=creation)
                with self.assertRaisesRegex(SandboxCleanupError, "Ambiguous"):
                    self.execute(fake)
                self.assertTrue((self.state_dir / "pending.json").is_file())
                with patch("investigator.sandbox.platform.system", return_value="Linux"):
                    provider = DockerRunsc(IMAGE, state_dir=self.state_dir, _runner=fake, _docker="/fake/docker")
                    self.assertEqual(provider.reconcile(apply=True, confirm_daemon_quiescent=True)["status"], "reconciled")
