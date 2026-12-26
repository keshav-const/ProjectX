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
import subprocess
import tarfile
import tempfile
import time
from typing import Callable, Literal

from . import RUNNER_VERSION, SCHEMA_VERSION
from .process import run_bounded
from .snapshot import Snapshot, build_snapshot
from .runtime import Runtime, local_runtime, validate_selector
from .sandbox import DockerRunsc
from .offline import DependencyBundle, prepare_dependencies

Status = Literal["pass", "assertion_failed", "error", "timeout"]
Verdict = Literal["reproduced", "not_reproduced", "inconclusive"]
MAX_WITNESS_BYTES = 256 * 1024
MAX_OUTPUT_BYTES = 12000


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
    runtime_version: str | None = None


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


def _observe(snapshot: Snapshot, sha: str, role: str, attempt: int, witness: bytes,
             test_id: str, timeout: float, runtime: Runtime, cancelled: Callable[[], bool] | None = None) -> Observation:
    started = time.monotonic()
    def observation(status: Status, **kwargs) -> Observation:
        return Observation(role, sha, attempt, status, round((time.monotonic() - started) * 1000), **kwargs)

    if cancelled is not None and cancelled():
        return observation("error", detail="Witness stopped: cancelled")
    try:
        with tempfile.TemporaryDirectory(prefix="projectx-") as directory:
            root = Path(directory)
            checkout = root / "checkout"
            checkout.mkdir()
            snapshot.extract(checkout)
            test_path = root / runtime.witness_filename
            test_path.write_bytes(witness)
            result_path = root / "result.json"
            home = root / "home"
            home.mkdir()
            # Minimize inherited credentials. This does not prevent a trusted
            # subprocess accessing the host filesystem/network; see security docs.
            env = {"PATH": os.defpath, "HOME": str(home), "TMPDIR": str(root),
                   "LANG": "C.UTF-8", "PYTHONIOENCODING": "utf-8"}
            outcome = run_bounded(
                runtime.command(checkout, test_path, test_id, result_path),
                cwd=checkout, env=env, timeout=timeout, cancelled=cancelled,
            )
            logs = {"stdout": outcome.stdout, "stderr": outcome.stderr}
            if outcome.reason == "timeout":
                return observation("timeout", detail="Witness timed out", **logs)
            if outcome.reason != "completed":
                return observation("error", detail=f"Witness stopped: {outcome.reason}", **logs)
            if outcome.returncode != 0 or not result_path.is_file() or result_path.is_symlink():
                return observation("error", detail=f"Harness exited {outcome.returncode} without a valid result", **logs)
            with result_path.open("rb") as result_file:
                data = result_file.read(100_001)
            if len(data) > 100_000:
                return observation("error", detail="Harness report exceeds limit", **logs)
            payload = json.loads(data)
            if not isinstance(payload, dict):
                return observation("error", detail="Invalid harness report", **logs)
            status = payload.get("status")
            signature = payload.get("failure_signature")
            if status not in ("pass", "assertion_failed", "error"):
                return observation("error", detail="Invalid harness status", **logs)
            if status == "assertion_failed" and not (isinstance(signature, str) and re.fullmatch(r"[0-9a-f]{64}", signature)):
                return observation("error", detail="Missing assertion evidence", **logs)
            return observation(status, failure_signature=signature if status == "assertion_failed" else None,
                               detail=str(payload.get("detail", ""))[-MAX_OUTPUT_BYTES:], **logs)
    except (OSError, ValueError, subprocess.SubprocessError, tarfile.TarError) as exc:
        return observation("error", detail=str(exc)[-MAX_OUTPUT_BYTES:])


def _observe_candidate(provider: DockerRunsc, snapshot: Snapshot, sha: str, role: str, attempt: int,
                       witness: bytes, test_id: str, timeout: float,
                       cancelled: Callable[[], bool] | None, dependency_bundle: DependencyBundle | None = None) -> Observation:
    started = time.monotonic()
    # Preflight/daemon/cleanup failures propagate. Never retry using the host.
    result = provider.execute(snapshot, witness, test_id, timeout, cancelled, dependency_bundle=dependency_bundle)
    return Observation(role, sha, attempt, result.status, round((time.monotonic() - started) * 1000),
                       result.failure_signature, result.detail, result.stdout, result.stderr,
                       result.runtime_version)


def investigate(repo: Path, known_good: str, suspect: str, witness_path: Path,
                test_id: str, *, repeats: int = 2, timeout: float = 15,
                trust_local_code: bool = False, runtime_name: str = "python-unittest", sandbox_image_id: str | None = None, dependency_cache: Path | None = None, sandbox_state_dir: Path | None = None, cancelled: Callable[[], bool] | None = None) -> dict:
    if not trust_local_code:
        raise ValueError("Explicit trust is required for local code execution. Do not use untrusted repositories or witnesses.")
    if os.name != "posix":
        raise ValueError("The local runner currently supports POSIX (Linux/macOS) only.")
    if not 2 <= repeats <= 5 or not 0.1 <= timeout <= 120:
        raise ValueError("Repeats must be 2–5 and timeout must be 0.1–120 seconds")
    if dependency_cache is not None and (sandbox_image_id is None or runtime_name != "node-typescript"):
        raise ValueError("Offline dependency cache requires the isolated Node profile")
    validate_selector(runtime_name, test_id)
    if sandbox_state_dir is not None and sandbox_image_id is None:
        raise ValueError("Worker state directory requires isolated execution")
    provider = DockerRunsc(sandbox_image_id, runtime_name, **({"state_dir": sandbox_state_dir} if sandbox_state_dir is not None else {})) if sandbox_image_id is not None else None
    # Candidate execution must never depend on a host language interpreter.
    runtime = local_runtime(runtime_name) if provider is None else None
    repo = repo.resolve(strict=True)
    with witness_path.open("rb") as source:
        witness = source.read(MAX_WITNESS_BYTES + 1)
    if not witness or len(witness) > MAX_WITNESS_BYTES:
        raise ValueError("Witness file must be nonempty and at most 256 KiB")
    good_sha, suspect_sha = resolve_commit(repo, known_good), resolve_commit(repo, suspect)
    if good_sha == suspect_sha:
        raise ValueError("Known-good and suspect refs resolve to the same commit")
    with tempfile.TemporaryDirectory(prefix="projectx-inputs-") as directory:
        root = Path(directory)
        good = build_snapshot(repo, good_sha, root / "good.tar")
        bad = build_snapshot(repo, suspect_sha, root / "suspect.tar")
        bundles = {"known_good": None, "suspect": None}
        if provider is not None and runtime_name == "node-typescript":
            # Resolve both closures once before any guest runs. Never install on the host.
            bundles["known_good"] = prepare_dependencies(good, dependency_cache, root / "good-deps.tar")
            bundles["suspect"] = prepare_dependencies(bad, dependency_cache, root / "suspect-deps.tar")
        observations = []
        guest_version = None
        for attempt in range(1, repeats + 1):
            for role, sha, snapshot in (("known_good", good_sha, good), ("suspect", suspect_sha, bad)):
                if provider is None:
                    observation = _observe(snapshot, sha, role, attempt, witness, test_id, timeout, runtime, cancelled)
                else:
                    observation = _observe_candidate(provider, snapshot, sha, role, attempt, witness, test_id, timeout, cancelled, bundles[role])
                    if observation.runtime_version is not None:
                        if guest_version is None:
                            guest_version = observation.runtime_version
                        elif guest_version != observation.runtime_version:
                            observation = Observation(
                                role, sha, attempt, "error", observation.duration_ms,
                                detail="Guest runtime version changed across attempts", stdout=observation.stdout,
                                stderr=observation.stderr, runtime_version=observation.runtime_version,
                            )
                observations.append(observation)
    runtime_version = runtime.version if provider is None else guest_version or "unavailable"
    mode = "trusted_local_subprocess" if provider is None else "experimental_docker_runsc"
    limitations = [
        "Trusted local execution only; no OS or network sandbox." if provider is None else
        "Experimental candidate profile; live isolation enforcement has not been independently validated. Run only trusted fixtures.",
        "A single differential witness demonstrates only the tested behavior, not the absence of other defects.",
    ]
    return {
        "schema_version": SCHEMA_VERSION,
        "runner_version": RUNNER_VERSION,
        "runtime": {"name": runtime_name, "version": runtime_version},
        **({"sandbox": provider.policy.metadata()} if provider is not None else {}),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "execution_mode": mode,
        "environment": {"python": platform.python_version(), "platform": platform.system(), "machine": platform.machine()},
        "known_good_commit": good_sha,
        "input_manifests": {
            role: {**snapshot.manifest, **({"dependency_bundle": bundles[role].manifest} if bundles[role] is not None else {})}
            for role, snapshot in (("known_good", good), ("suspect", bad))
        },
        "suspect_commit": suspect_sha,
        "witness": {"name": witness_path.name, "sha256": hashlib.sha256(witness).hexdigest(), "test_id": test_id},
        "repeats": repeats,
        "timeout_seconds": timeout,
        "verdict": classify(observations, repeats),
        "observations": [asdict(o) for o in observations],
        "limitations": limitations,
    }
