"""Commit-pinned, repeated differential execution for trusted local Python code."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
from typing import Literal

from . import RUNNER_VERSION, SCHEMA_VERSION

Status = Literal["pass", "assertion_failed", "error", "timeout"]
Verdict = Literal["reproduced", "not_reproduced", "inconclusive"]
MAX_WITNESS_BYTES = 256 * 1024
MAX_SNAPSHOT_BYTES = 64 * 1024 * 1024
MAX_OUTPUT_BYTES = 12000
TEST_ID = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\.test_[A-Za-z0-9_]+$")
HARNESS = Path(__file__).with_name("harness.py").resolve()


@dataclass(frozen=True)
class Observation:
    role: str
    commit: str
    attempt: int
    status: Status
    duration_ms: int
    failure_signature: str | None = None
    detail: str = ""
    stdout: str = ""
    stderr: str = ""


def classify(observations: list[Observation], repeats: int) -> Verdict:
    """Require known-good passes and the same assertion failure on every suspect run."""
    good = [o for o in observations if o.role == "known_good"]
    suspect = [o for o in observations if o.role == "suspect"]
    if repeats < 2 or len(observations) != 2 * repeats or len(good) != repeats or len(suspect) != repeats:
        return "inconclusive"
    if any({o.attempt for o in runs} != set(range(1, repeats + 1)) for runs in (good, suspect)):
        return "inconclusive"
    if len({o.commit for o in good}) != 1 or len({o.commit for o in suspect}) != 1 or good[0].commit == suspect[0].commit:
        return "inconclusive"
    if any(o.status != "pass" for o in good):
        return "inconclusive"
    if all(o.status == "pass" for o in suspect):
        return "not_reproduced"
    signatures = {o.failure_signature for o in suspect}
    if all(o.status == "assertion_failed" for o in suspect) and len(signatures) == 1 and None not in signatures:
        return "reproduced"
    return "inconclusive"


def _git(repo: Path, *args: str) -> bytes:
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True,
        timeout=30,
    ).stdout


def resolve_commit(repo: Path, ref: str) -> str:
    sha = _git(repo, "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}").decode().strip()
    if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", sha):
        raise ValueError("Unable to resolve a full commit ID")
    return sha


def _snapshot(repo: Path, sha: str, directory: Path) -> None:
    # Source tree from Git, not the developer's dirty working directory.
    # Limit archive bytes before reading them into memory.
    with tempfile.TemporaryFile() as archive_file:
        subprocess.run(["git", "-C", str(repo), "archive", "--format=tar", sha],
                       stdout=archive_file, stderr=subprocess.PIPE, check=True, timeout=30)
        if archive_file.tell() > MAX_SNAPSHOT_BYTES:
            raise ValueError("Snapshot exceeds 64 MiB local runner limit")
        archive_file.seek(0)
        with tarfile.open(fileobj=archive_file, mode="r:") as archive:
            # PEP 706 data filter blocks unsafe paths and links; disallow all
            # links entirely for this initial small-repository runner.
            members = archive.getmembers()
            if any(not (m.isfile() or m.isdir()) for m in members):
                raise ValueError("Snapshot contains unsupported links or special files")
            archive.extractall(directory, members=members, filter="data")


def _tail(file) -> str:
    size = file.tell()
    file.seek(max(0, size - MAX_OUTPUT_BYTES))
    return file.read().decode("utf-8", errors="replace")


def _observe(repo: Path, sha: str, role: str, attempt: int, witness: bytes,
             test_id: str, timeout: float) -> Observation:
    started = time.monotonic()
    def observation(status: Status, **kwargs) -> Observation:
        return Observation(role, sha, attempt, status, round((time.monotonic() - started) * 1000), **kwargs)

    try:
        with tempfile.TemporaryDirectory(prefix="projectx-") as directory:
            root = Path(directory)
            checkout = root / "checkout"
            checkout.mkdir()
            _snapshot(repo, sha, checkout)
            test_path = root / "witness.py"
            test_path.write_bytes(witness)
            result_path = root / "result.json"
            home = root / "home"
            home.mkdir()
            # Minimize inherited credentials. This does not prevent a trusted
            # subprocess accessing the host filesystem/network; see security docs.
            env = {"PATH": os.defpath, "HOME": str(home), "TMPDIR": str(root),
                   "LANG": "C.UTF-8", "PYTHONIOENCODING": "utf-8"}
            with tempfile.TemporaryFile() as stdout, tempfile.TemporaryFile() as stderr:
                process = subprocess.Popen(
                    [sys.executable, "-I", str(HARNESS), str(checkout), str(test_path),
                     test_id, str(result_path)], cwd=checkout, env=env,
                    stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr,
                    start_new_session=True,
                )
                try:
                    process.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    process.wait()
                    return observation("timeout", detail="Witness timed out", stdout=_tail(stdout), stderr=_tail(stderr))
                if process.returncode != 0 or not result_path.is_file():
                    return observation("error", detail=f"Harness exited {process.returncode} without a valid result",
                                       stdout=_tail(stdout), stderr=_tail(stderr))
                if result_path.stat().st_size > 100_000:
                    return observation("error", detail="Harness report exceeds limit")
                payload = json.loads(result_path.read_text(encoding="utf-8"))
                if not isinstance(payload, dict):
                    return observation("error", detail="Invalid harness report")
                status = payload.get("status")
                signature = payload.get("failure_signature")
                if status not in ("pass", "assertion_failed", "error"):
                    return observation("error", detail="Invalid harness status")
                if status == "assertion_failed" and not (isinstance(signature, str) and re.fullmatch(r"[0-9a-f]{64}", signature)):
                    return observation("error", detail="Missing assertion evidence")
                return observation(status, failure_signature=signature if status == "assertion_failed" else None,
                                   detail=str(payload.get("detail", ""))[-MAX_OUTPUT_BYTES:],
                                   stdout=_tail(stdout), stderr=_tail(stderr))
    except (OSError, ValueError, subprocess.SubprocessError, tarfile.TarError) as exc:
        return observation("error", detail=str(exc)[-MAX_OUTPUT_BYTES:])


def investigate(repo: Path, known_good: str, suspect: str, witness_path: Path,
                test_id: str, *, repeats: int = 2, timeout: float = 15,
                trust_local_code: bool = False) -> dict:
    if not trust_local_code:
        raise ValueError("Explicit trust is required for local code execution. Do not use untrusted repositories or witnesses.")
    if os.name != "posix":
        raise ValueError("The local runner currently supports POSIX (Linux/macOS) only.")
    if not 2 <= repeats <= 5 or not 0.1 <= timeout <= 120:
        raise ValueError("Repeats must be 2–5 and timeout must be 0.1–120 seconds")
    if not TEST_ID.fullmatch(test_id):
        raise ValueError("Select exactly one unittest method: Class.test_method")
    repo = repo.resolve(strict=True)
    with witness_path.open("rb") as source:
        witness = source.read(MAX_WITNESS_BYTES + 1)
    if not witness or len(witness) > MAX_WITNESS_BYTES:
        raise ValueError("Witness file must be nonempty and at most 256 KiB")
    good_sha, suspect_sha = resolve_commit(repo, known_good), resolve_commit(repo, suspect)
    if good_sha == suspect_sha:
        raise ValueError("Known-good and suspect refs resolve to the same commit")
    observations = [
        _observe(repo, sha, role, attempt, witness, test_id, timeout)
        for attempt in range(1, repeats + 1)
        for role, sha in (("known_good", good_sha), ("suspect", suspect_sha))
    ]
    return {
        "schema_version": SCHEMA_VERSION,
        "runner_version": RUNNER_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "execution_mode": "trusted_local_subprocess",
        "environment": {"python": platform.python_version(), "platform": platform.system(), "machine": platform.machine()},
        "known_good_commit": good_sha,
        "suspect_commit": suspect_sha,
        "witness": {"name": witness_path.name, "sha256": hashlib.sha256(witness).hexdigest(), "test_id": test_id},
        "repeats": repeats,
        "timeout_seconds": timeout,
        "verdict": classify(observations, repeats),
        "observations": [asdict(o) for o in observations],
        "limitations": ["Trusted local execution only; no OS or network sandbox.", "A single differential witness demonstrates only the tested behavior, not the absence of other defects."],
    }
