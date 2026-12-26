"""Experimental Docker/runsc transport. Never falls back to host execution."""
from __future__ import annotations

from dataclasses import dataclass
import io
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import tarfile
import tempfile
from typing import BinaryIO, Callable
import uuid

from .process import ProcessOutcome, run_bounded
from .sandbox_policy import LABEL, SandboxPolicy
from .snapshot import Snapshot
from .runtime import valid_version
from .offline import DependencyBundle, MAX_BUNDLE

HERE = Path(__file__).resolve().parent
CLIENT_LIMIT = 256 * 1024


class SandboxError(RuntimeError):
    """Candidate provider failed; do not retry on a different runtime."""


class SandboxCleanupError(SandboxError):
    """Worker must be quarantined until an operator verifies cleanup."""


@dataclass(frozen=True)
class GuestResult:
    status: str
    failure_signature: str | None = None
    detail: str = ""
    stdout: str = ""
    stderr: str = ""
    runtime_version: str | None = None


def make_payload(snapshot: Snapshot, witness: bytes, target: BinaryIO, runtime_name: str = "python-unittest", dependency_bundle: DependencyBundle | None = None) -> None:
    profiles = {"python-unittest": ("witness.py", "harness.py"),
                "node-typescript": ("witness.mts", "harness-node.mjs")}
    if runtime_name not in profiles:
        raise ValueError("Unsupported sandbox runtime")
    witness_name, harness_name = profiles[runtime_name]
    if dependency_bundle is not None and runtime_name != "node-typescript":
        raise ValueError("Offline dependencies supported only in the isolated Node profile")
    if not witness or len(witness) > 256 * 1024:
        raise ValueError("Invalid witness byte length")
    # Deterministic names and metadata; no repo paths, usernames, credentials,
    # symlinks or arbitrary host mounts are passed to the daemon.
    with tarfile.open(fileobj=target, mode="w") as archive:
        with snapshot.path.open("rb") as source:
            member = tarfile.TarInfo("source.tar")
            member.mode = 0o600
            member.size = snapshot.manifest["archive_bytes"]
            archive.addfile(member, source)
        if dependency_bundle is not None:
            size = dependency_bundle.manifest["archive_bytes"]
            if not 0 < size <= MAX_BUNDLE or dependency_bundle.path.stat().st_size != size:
                raise ValueError("Offline bundle size mismatch")
            with dependency_bundle.path.open("rb") as source:
                member = tarfile.TarInfo("dependencies.tar")
                member.mode, member.size = 0o600, size
                archive.addfile(member, source)
        for name, data in ((witness_name, witness), (harness_name, (HERE / harness_name).read_bytes()),
                           ("process.py", (HERE / "process.py").read_bytes())):
            member = tarfile.TarInfo(name)
            member.mode, member.size = 0o600, len(data)
            archive.addfile(member, io.BytesIO(data))
    target.seek(0)


def parse_guest(output: str, runtime_name: str = "python-unittest") -> GuestResult:
    try:
        payload = json.loads(output)
        status = payload["status"]
        signature = payload["failure_signature"]
        version = payload["runtime_version"]
        if (status not in ("pass", "assertion_failed", "error", "timeout")
                or not (valid_version(runtime_name, version) or (version is None and status == "error"))
                or (status == "assertion_failed" and not re.fullmatch(r"[0-9a-f]{64}", signature or ""))
                or (status != "assertion_failed" and signature is not None)):
            raise ValueError("Invalid structured result")
        for key in ("detail", "stdout", "stderr"):
            if not isinstance(payload[key], str) or len(payload[key]) > 12000:
                raise ValueError("Excessive or malformed guest output")
        return GuestResult(status, signature, payload["detail"], payload["stdout"], payload["stderr"], version)
    except (ValueError, KeyError, TypeError, AttributeError):
        return GuestResult("error", detail="Missing or malformed guest result")


class DockerRunsc:
    """Local dedicated Linux daemon only. Injectable runner for unit tests."""

    def __init__(self, image_id: str, runtime_name: str = "python-unittest", *, _runner=run_bounded, _docker: str | None = None):
        self.policy = SandboxPolicy(image_id, runtime_name)
        if platform.system() != "Linux":
            raise SandboxError("Dedicated Linux Docker worker required")
        docker = _docker or shutil.which("docker")
        if not docker:
            raise SandboxError("Docker executable unavailable; no fallback will run")
        self.docker = str(Path(docker).resolve())
        self.runner = _runner

    def _call(self, root: Path, args: list[str], *, timeout: float = 15,
              stdin: BinaryIO | None = None, cancelled: Callable[[], bool] | None = None) -> ProcessOutcome:
        # Ignore DOCKER_HOST/CONTEXT/TLS and credentials from the operator's
        # shell. The trusted daemon must be available on the local Unix socket.
        return self.runner(
            [self.docker, "--host", "unix:///var/run/docker.sock", "--config", str(root), *args],
            cwd=root, env={"PATH": os.defpath, "HOME": str(root), "LANG": "C.UTF-8"},
            timeout=timeout, output_limit=CLIENT_LIMIT, tail_limit=CLIENT_LIMIT,
            stdin=stdin, cancelled=cancelled,
        )

    def _json(self, root: Path, args: list[str]) -> dict:
        result = self._call(root, args)
        if result.reason != "completed" or result.returncode != 0:
            raise SandboxError(f"Docker preflight/inspection failed: {args[0]}")
        try:
            value = json.loads(result.stdout)
            if not isinstance(value, dict):
                raise ValueError("Expected JSON object")
            return value
        except ValueError as exc:
            raise SandboxError("Malformed Docker inspection response") from exc

    def _preflight(self, root: Path) -> None:
        self.policy.verify_daemon(self._json(root, ["info", "--format", "{{json .}}"]))
        self.policy.verify_image(self._json(root, ["image", "inspect", "--format", "{{json .}}", self.policy.image_id]))

    def _cleanup(self, root: Path, name: str) -> None:
        # Always remove even when create/start timed out or was cancelled. A
        # killed Docker CLI is not proof that daemon-side execution stopped.
        try:
            self._call(root, ["container", "rm", "--force", name])
            remaining = self._call(root, ["container", "ls", "--all", "--filter", f"label={LABEL}",
                                          "--format", "{{.Names}}"])
            if remaining.reason != "completed" or remaining.returncode != 0 or name in remaining.stdout.splitlines():
                raise SandboxCleanupError(f"Cannot verify cleanup of {name}; quarantine worker")
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            raise SandboxCleanupError(f"Cannot verify cleanup of {name}; quarantine worker") from exc

    def execute(self, snapshot: Snapshot, witness: bytes, test_id: str, timeout: float,
                cancelled: Callable[[], bool] | None = None, *, dependency_bundle: DependencyBundle | None = None) -> GuestResult:
        if cancelled is not None and cancelled():
            return GuestResult("error", detail="Sandbox cancelled before creation")
        name = "projectx-investigation-" + uuid.uuid4().hex
        guest_code = (HERE / "sandbox_guest.py").read_text(encoding="utf-8")
        create = self.policy.create_args(name, guest_code, test_id, timeout)
        with tempfile.TemporaryDirectory(prefix="projectx-docker-client-") as folder:
            root = Path(folder)
            # Check availability before sending any repository/witness bytes.
            self._preflight(root)
            with tempfile.TemporaryFile() as payload:
                make_payload(snapshot, witness, payload, self.policy.runtime_name, dependency_bundle)
                try:
                    created = self._call(root, create)
                    if created.reason != "completed" or created.returncode != 0 or not re.fullmatch(r"[0-9a-f]{64}", created.stdout.strip()):
                        return GuestResult("error", detail="Sandbox creation failed")
                    outcome = self._call(root, ["container", "start", "--attach", "--interactive", name],
                                         timeout=timeout + 20, stdin=payload, cancelled=cancelled)
                    if outcome.reason == "timeout":
                        return GuestResult("timeout", detail="Sandbox wall-clock deadline exceeded")
                    if outcome.reason != "completed" or outcome.returncode != 0:
                        return GuestResult("error", detail=f"Sandbox stopped: {outcome.reason}; exit {outcome.returncode}")
                    state = self._json(root, ["container", "inspect", "--format", "{{json .State}}", name])
                    if state.get("Running") is not False or state.get("ExitCode") != 0 or state.get("OOMKilled") is not False:
                        return GuestResult("error", detail="Sandbox did not exit cleanly")
                    return parse_guest(outcome.stdout, self.policy.runtime_name)
                finally:
                    self._cleanup(root, name)
