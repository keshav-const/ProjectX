"""Fixed Python bootstrap transported as code, invoked ONLY inside candidate guest.

The controller selects a fixed runtime profile and four regular-file members.
Guest output is unauthenticated observation data, never a security attestation.
"""
import json
import os
from pathlib import Path
import platform
import re
import shutil
import sys
import tarfile

MAX_SOURCE = 64 * 1024 * 1024
PROFILES = {"python-unittest": ("witness.py", "harness.py"),
            "node-typescript": ("witness.mts", "harness-node.mjs")}


def receive_payload(root, stream, runtime_name):
    witness_name, harness_name = PROFILES[runtime_name]
    limits = {"source.tar": MAX_SOURCE, witness_name: 256 * 1024,
              harness_name: 64 * 1024, "process.py": 64 * 1024}
    required = set(limits)
    if runtime_name == "node-typescript":
        limits["dependencies.tar"] = 8 * 1024 * 1024
    seen = set()
    with tarfile.open(fileobj=stream, mode="r|") as archive:
        for member in archive:
            if member.name not in limits or member.name in seen or not member.isfile() or member.issparse():
                raise ValueError("Invalid input member")
            if not 0 <= member.size <= limits[member.name]:
                raise ValueError("Input member exceeds budget")
            seen.add(member.name)
            with archive.extractfile(member) as source, (root / member.name).open("xb") as target:
                shutil.copyfileobj(source, target, length=65536)
    if not required.issubset(seen):
        raise ValueError("Missing input member")
    return "dependencies.tar" in seen


def run_guest(root, stream, runtime_name, test_id, timeout, node_executable="/usr/local/bin/node"):
    # Production always supplies /work and the fixed interpreter path. The
    # parameterized function lets local tests exercise only synthetic fixtures.
    response = {"status": "error", "failure_signature": None, "detail": "",
                "stdout": "", "stderr": "", "runtime_version": None}
    try:
        if sys.version_info < (3, 12):
            raise ValueError("Guest bootstrap Python 3.12+ required")
        witness_name, harness_name = PROFILES[runtime_name]
        inputs, checkout, home = root / "input", root / "checkout", root / "home"
        for path in (inputs, checkout, home):
            path.mkdir()
        has_dependencies = receive_payload(inputs, stream, runtime_name)
        # Source bytes were bounded and validated independently by the controller.
        with tarfile.open(inputs / "source.tar", "r:") as archive:
            archive.extractall(checkout, filter="data")
        if has_dependencies:
            # Controller built this regular-file-only archive from verified lock
            # tarballs. /work/node_modules is an ancestor of witness and checkout.
            with tarfile.open(inputs / "dependencies.tar", "r:") as archive:
                if any(not member.isfile() or not member.name.startswith("node_modules/") or member.issparse()
                       for member in archive.getmembers()):
                    raise ValueError("Invalid dependency bundle")
                archive.extractall(root, filter="data")
        sys.path.insert(0, str(inputs))
        try:
            from process import run_bounded
        finally:
            sys.path.pop(0)
        env = {"PATH": os.defpath, "HOME": str(home), "TMPDIR": "/tmp",
               "LANG": "C.UTF-8", "PYTHONIOENCODING": "utf-8"}
        if runtime_name == "python-unittest":
            response["runtime_version"] = platform.python_version()
            command_prefix = [sys.executable, "-I"]
            witness = inputs / witness_name
        else:
            # Probe the actual guest binary; the controller's Node version is irrelevant.
            probe = run_bounded([node_executable, "--version"], cwd=inputs, env=env, timeout=5)
            match = re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)", probe.stdout.strip())
            if probe.reason != "completed" or probe.returncode or not match or (int(match[1]), int(match[2])) < (24, 12):
                raise ValueError("Guest Node 24.12+ required")
            response["runtime_version"] = probe.stdout.strip()
            command_prefix = [node_executable]
            # Same layout as the local adapter: witness imports ./checkout/file.mts.
            witness = root / witness_name
            (inputs / witness_name).rename(witness)
        result = root / "result.json"
        outcome = run_bounded(
            [*command_prefix, str(inputs / harness_name), str(checkout), str(witness), test_id, str(result)],
            cwd=checkout, env=env, timeout=timeout,
        )
        response.update(stdout=outcome.stdout, stderr=outcome.stderr)
        if outcome.reason == "timeout":
            response.update(status="timeout", detail="Guest witness timed out")
        elif outcome.reason != "completed":
            response["detail"] = f"Guest witness stopped: {outcome.reason}"
        elif outcome.returncode or not result.is_file() or result.is_symlink():
            response["detail"] = "Guest harness did not produce a result"
        else:
            with result.open("rb") as stream:
                data = stream.read(100_001)
            if len(data) > 100_000:
                raise ValueError("Guest result exceeds budget")
            payload = json.loads(data)
            if not isinstance(payload, dict):
                raise ValueError("Invalid guest result")
            response.update(status=payload.get("status"), failure_signature=payload.get("failure_signature"),
                            detail=str(payload.get("detail", ""))[-12000:])
    except Exception as exc:
        response.update(status="error", failure_signature=None, detail=str(exc)[-12000:])
    return response


def main():
    runtime_name, test_id, timeout = sys.argv[1:]
    response = run_guest(Path("/work"), sys.stdin.buffer, runtime_name, test_id, float(timeout))
    print(json.dumps(response, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
