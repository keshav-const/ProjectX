import unittest

from investigator.sandbox_policy import SandboxPolicy


class SandboxPolicyTests(unittest.TestCase):
    image_id = "sha256:" + "a" * 64
    name = "projectx-investigation-" + "b" * 32

    def setUp(self):
        self.policy = SandboxPolicy(self.image_id)
        self.daemon = {"OSType": "linux", "Runtimes": {"runsc": {}},
                       "MemoryLimit": True, "SwapLimit": True, "CpuCfsQuota": True, "PidsLimit": True}
        self.image = {"Id": self.image_id, "Os": "linux", "Config": {"Volumes": None}}

    def test_requires_immutable_image_id(self):
        for invalid in ("python:latest", "python@sha256:" + "a" * 64, "sha256:short", "--privileged"):
            with self.assertRaises(ValueError):
                SandboxPolicy(invalid)

    def test_fails_closed_for_missing_runsc_or_limits(self):
        self.policy.verify_daemon(self.daemon)
        for key, value in (("Runtimes", {"runc": {}}), ("OSType", "windows"), ("MemoryLimit", False),
                           ("SwapLimit", False), ("CpuCfsQuota", False), ("PidsLimit", False)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.policy.verify_daemon({**self.daemon, key: value})

    def test_image_identity_and_volume_declarations(self):
        self.policy.verify_image(self.image)
        for value in ({**self.image, "Id": "sha256:" + "b" * 64},
                      {**self.image, "Config": {"Volumes": {"/data": {}}}}):
            with self.assertRaises(ValueError):
                self.policy.verify_image(value)

    def test_create_flags_are_fixed_and_no_host_mount_or_socket(self):
        command = self.policy.create_args(self.name, "trusted_guest", "Example.test_case", 2)
        for option, expected in (("--runtime", "runsc"), ("--pull", "never"), ("--network", "none"),
                                 ("--user", "65532:65532"), ("--memory", "512m"),
                                 ("--memory-swap", "512m"), ("--cpus", "1"), ("--pids-limit", "64"),
                                 ("--cap-drop", "ALL"), ("--log-driver", "none")):
            self.assertEqual(command[command.index(option) + 1], expected)
        self.assertIn("--read-only", command)
        self.assertIn("no-new-privileges", command)
        for flag in ("--privileged", "--mount", "--volume", "-v", "--pid", "--ipc", "--device", "--env-file"):
            self.assertNotIn(flag, command)
        self.assertEqual(command[command.index(self.image_id) + 1:], ["-I", "-c", "trusted_guest", "python-unittest", "Example.test_case", "2"])
        self.assertEqual(self.policy.metadata()["validation"], "experimental_unverified")

    def test_invalid_caller_values_never_become_flags(self):
        for name, test_id, timeout in (("--privileged", "A.test_b", 2),
                                       (self.name, "--privileged", 2),
                                       (self.name, "A.test_b", float("nan"))):
            with self.assertRaises(ValueError):
                self.policy.create_args(name, "trusted_guest", test_id, timeout)

    def test_node_profile_selects_native_typescript_only(self):
        policy = SandboxPolicy(self.image_id, "node-typescript")
        command = policy.create_args(self.name, "trusted_guest", "test_case", 2)
        self.assertEqual(command[command.index(self.image_id) + 1:], ["-I", "-c", "trusted_guest", "node-typescript", "test_case", "2"])
        self.assertEqual(policy.metadata()["profile"], "docker-runsc-offline-node-v1")
        with self.assertRaises(ValueError):
            policy.create_args(self.name, "trusted_guest", "A.test_case", 2)
