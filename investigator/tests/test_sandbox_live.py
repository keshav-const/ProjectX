"""Opt-in real candidate tests. Run ONLY on a disposable dedicated Linux worker.

Absent PROJECTX_LIVE_SANDBOX_IMAGE_ID genuinely skips the live tests. Never
treat mocked policy tests as live enforcement or these probes as an escape audit.
"""
import os
import json
import sys
import ipaddress
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from investigator.engine import investigate
from investigator.sandbox import DockerRunsc, SandboxCleanupError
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

    def docker(self, *args):
        return subprocess.check_output(["docker", "--host", "unix:///var/run/docker.sock", *args],
                                       text=True, timeout=10).strip()

    def test_live_controlled_egress_denial(self):
        # A real, reachable synthetic endpoint on the dedicated host's bridge.
        # Never contact a third-party or production endpoint.
        gateway = str(ipaddress.IPv4Address(self.docker("network", "inspect", "bridge", "--format", "{{(index .IPAM.Config 0).Gateway}}")))
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
            server.bind((gateway, 0))
            server.listen(2)
            server.settimeout(2)
            endpoint = (gateway, server.getsockname()[1])
            # Positive control: verify the exact endpoint is listening.
            with socket.create_connection(endpoint, timeout=1):
                conn, _ = server.accept()
                conn.close()
            source = f"""import socket, unittest
class Probe(unittest.TestCase):
    def test_case(self):
        with self.assertRaises(OSError):
            with socket.create_connection({endpoint!r}, timeout=0.6):
                pass
"""
            result = self.execute(source)
            self.assertEqual(result.status, "pass", result)
            server.settimeout(0.2)
            with self.assertRaises(socket.timeout):
                server.accept()

    def test_live_tmpfs_bounds(self):
        # Bounded sequential writes (at most the declared limit + 1 MiB per
        # mount); always delete the synthetic file even on failed assertions.
        source = """import errno, os, unittest
from pathlib import Path
class Probe(unittest.TestCase):
    def test_case(self):
        for folder, limit in (("/tmp",16),("/work",160),("/dev/shm",8)):
            path = Path(folder) / "projectx-budget-probe"
            exhausted = False
            try:
                with path.open("xb", buffering=0) as stream:
                    chunk = b"x" * (1024*1024)
                    for _ in range(limit+1):
                        try:
                            stream.write(chunk)
                        except OSError as err:
                            self.assertEqual(err.errno, errno.ENOSPC)
                            exhausted = True
                            break
                self.assertTrue(exhausted, folder)
            finally:
                path.unlink(missing_ok=True)
"""
        result = self.execute(source, timeout=20)
        self.assertEqual(result.status, "pass", result)

    def test_live_bounded_process_creation_limit(self):
        # At most 70 small, short-lived sleep processes on the disposable VM.
        # A successful 70th spawn is a failed security gate, not a pass.
        source = """import errno, subprocess, unittest
class Probe(unittest.TestCase):
    def test_case(self):
        children = []
        denied = False
        try:
            for _ in range(70):
                try:
                    children.append(subprocess.Popen(["/bin/sleep", "10"]))
                except OSError as err:
                    self.assertIn(err.errno, (errno.EAGAIN, errno.ENOMEM))
                    denied = True
                    break
            self.assertTrue(denied, f"created {len(children)} children")
        finally:
            for child in children:
                child.kill()
            for child in children:
                child.wait(timeout=2)
"""
        result = self.execute(source, timeout=15)
        self.assertEqual(result.status, "pass", result)

    def test_live_kernel_cgroup_controls_and_active_cancellation(self):
        # Read independent host-kernel controls for the actual running
        # container, not just Docker's requested HostConfig or guest reports.
        cancel = threading.Event()
        source = "import time, unittest\nclass Probe(unittest.TestCase):\n    def test_case(self): time.sleep(25)\n"
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(self.execute, source, 30, cancel.is_set)
            try:
                deadline = time.monotonic() + 12
                container_id = ""
                while time.monotonic() < deadline and not future.done():
                    ids = self.docker("container", "ls", "--filter", "label=io.projectx.ephemeral=investigation",
                                      "--filter", "status=running", "--no-trunc", "--format", "{{.ID}}").splitlines()
                    if ids:
                        self.assertEqual(len(ids), 1, "worker must be dedicated")
                        container_id = ids[0]
                        break
                    time.sleep(0.1)
                self.assertTrue(container_id, "no running candidate container observed")
                self.assertEqual(self.docker("container", "inspect", "--format", "{{.HostConfig.Runtime}}", container_id), "runsc")
                pid = int(self.docker("container", "inspect", "--format", "{{.State.Pid}}", container_id))
                group = next((line.split(":", 2)[2] for line in Path(f"/proc/{pid}/cgroup").read_text().splitlines()
                              if line.startswith("0::")), None)
                self.assertIsNotNone(group, "dedicated cgroup-v2 worker required for this probe")
                self.assertIn(container_id[:12], group, "kernel cgroup must belong to the observed container")
                cgroup = (Path("/sys/fs/cgroup") / group.lstrip("/")).resolve()
                self.assertTrue(cgroup.is_relative_to("/sys/fs/cgroup"))
                quota, period = (cgroup / "cpu.max").read_text().split()
                self.assertNotEqual(quota, "max")
                self.assertLessEqual(int(quota), int(period))
                self.assertEqual((cgroup / "memory.max").read_text().strip(), str(512 * 1024 * 1024))
                self.assertEqual((cgroup / "memory.swap.max").read_text().strip(), "0")
                self.assertEqual((cgroup / "pids.max").read_text().strip(), "64")
                print("Host kernel controls: cpu.max=" + quota + "/" + period + ", memory.max=536870912, memory.swap.max=0, pids.max=64", flush=True)
            finally:
                cancel.set()
            result = future.result(timeout=40)
            self.assertEqual(result.status, "error", result)
            self.assertIn("cancelled", result.detail)
        self.assertEqual(self.docker("container", "ls", "--all", "--filter", "label=io.projectx.ephemeral=investigation", "--format", "{{.ID}}"), "")


    def test_live_controller_exit_and_recovery(self):
        # A trusted child creates a real stopped container and exits without
        # cleanup, testing persistence across process death. Never run this
        # on an application daemon or with arbitrary repository code.
        state_dir = self.root / "crashed-controller"
        script = """
import os, sys, uuid
from pathlib import Path
from investigator.sandbox import DockerRunsc, HERE
from investigator.worker_state import PendingContainer
provider = DockerRunsc(sys.argv[1], state_dir=Path(sys.argv[2]))
root = Path(sys.argv[3])
with provider.journal.locked() as journal:
    daemon = provider._preflight(root)
    name = "projectx-investigation-" + uuid.uuid4().hex
    journal.begin(PendingContainer(name, provider.policy.image_id, provider.policy.runtime_name, daemon))
    command = provider.policy.create_args(name, (HERE / "sandbox_guest.py").read_text(), "Probe.test_case", 3)
    result = provider._call(root, command)
    if result.reason != "completed" or result.returncode != 0:
        raise RuntimeError("synthetic create failed: " + result.stderr)
    journal.mark_created(result.stdout.strip())
    os._exit(0)
"""
        subprocess.run([sys.executable, "-c", script, IMAGE_ID, str(state_dir), str(self.root)],
                       check=True, timeout=45)
        record = json.loads((state_dir / "pending.json").read_text())
        provider = DockerRunsc(IMAGE_ID, state_dir=state_dir)
        self.assertEqual(self.docker("container", "inspect", "--format", "{{.State.Status}}",
                                     record["container_id"]), "created")
        with self.assertRaisesRegex(SandboxCleanupError, "Pending"):
            provider.execute(self.snapshot, b"import unittest", "Probe.test_case", 3)
        cli = [sys.executable, "-m", "investigator.reconcile", "--state-dir", str(state_dir)]
        dry = json.loads(subprocess.check_output(cli, text=True, timeout=30))
        self.assertEqual(dry["status"], "pending")
        self.assertEqual(dry["container_id"], record["container_id"])
        # The test process is the only controller and its child has exited.
        # On the explicitly opted-in disposable hosted worker, also restart
        # Docker with the journaled stopped container before actual recovery.
        if os.environ.get("PROJECTX_LIVE_DAEMON_RESTART") == "1":
            self.assertEqual(os.environ.get("GITHUB_ACTIONS"), "true")
            self.assertEqual(os.environ.get("RUNNER_ENVIRONMENT"), "github-hosted")
            self.assertEqual(os.environ.get("GITHUB_REPOSITORY"), "keshav-const/ProjectX")
            self.assertEqual(os.environ.get("GITHUB_REF"), "refs/heads/projectx-v2")
            subprocess.run(["sudo", "systemctl", "restart", "docker"], check=True, timeout=45)
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                try:
                    if self.docker("info", "--format", "{{.ID}}") == record["daemon_id"]:
                        break
                except (subprocess.SubprocessError, OSError):
                    pass
                time.sleep(0.5)
            else:
                self.fail("daemon did not recover with its original identity")
            self.assertEqual(self.docker("container", "inspect", "--format", "{{.State.Status}}",
                                         record["container_id"]), "created")
            print("Recovered same daemon identity after real Docker service restart", flush=True)
        recovered = json.loads(subprocess.check_output(cli + ["--apply", "--confirm-daemon-quiescent"],
                                                       text=True, timeout=40))
        self.assertEqual(recovered["status"], "reconciled")
        self.assertFalse((state_dir / "pending.json").exists())
        self.assertEqual(self.docker("container", "ls", "--all", "--filter",
                                     "label=io.projectx.ephemeral=investigation", "--format", "{{.ID}}"), "")
        result = provider.execute(self.snapshot, b"import unittest\nclass Probe(unittest.TestCase):\n    def test_case(self): pass\n",
                                  "Probe.test_case", 3)
        self.assertEqual(result.status, "pass", result)
        print("Verified controller exit, quarantine, dry-run, exact cleanup and subsequent execution", flush=True)
