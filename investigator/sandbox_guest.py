"""Fixed Python bootstrap transported as code, invoked ONLY inside candidate guest.

Input is an operator-built tar stream with four fixed regular-file members.
Guest output is unauthenticated observation data, never a security attestation.
"""
import json
import os
from pathlib import Path
import platform
import shutil
import sys
import tarfile

MAX_SOURCE = 64 * 1024 * 1024
LIMITS = {"source.tar": MAX_SOURCE, "witness.py": 256 * 1024, "harness.py": 64 * 1024, "process.py": 64 * 1024}


def receive_payload(root):
    seen = set()
    with tarfile.open(fileobj=sys.stdin.buffer, mode="r|") as archive:
        for member in archive:
            if member.name not in LIMITS or member.name in seen or not member.isfile() or member.issparse():
                raise ValueError("Invalid input member")
            if not 0 <= member.size <= LIMITS[member.name]:
                raise ValueError("Input member exceeds budget")
            seen.add(member.name)
            with archive.extractfile(member) as source, (root / member.name).open("xb") as target:
                shutil.copyfileobj(source, target, length=65536)
    if seen != set(LIMITS):
        raise ValueError("Missing input member")


def main():
    # The controller uses a read-only root and bounded /work tmpfs. All guest
    # writes must stay there or in bounded /tmp. No host files are mounted.
    root = Path("/work")
    response = {"status": "error", "failure_signature": None, "detail": "",
                "stdout": "", "stderr": "", "runtime_version": platform.python_version()}
    try:
        if sys.version_info < (3, 12):
            raise ValueError("Guest Python 3.12+ required")
        test_id, timeout_text = sys.argv[1:]
        timeout = float(timeout_text)
        inputs = root / "input"
        checkout = root / "checkout"
        home = root / "home"
        for path in (inputs, checkout, home):
            path.mkdir()
        receive_payload(inputs)
        # Source bytes were bounded and validated independently by the controller.
        with tarfile.open(inputs / "source.tar", "r:") as archive:
            archive.extractall(checkout, filter="data")
        sys.path.insert(0, str(inputs))
        from process import run_bounded
        result = root / "result.json"
        outcome = run_bounded(
            [sys.executable, "-I", str(inputs / "harness.py"), str(checkout),
             str(inputs / "witness.py"), test_id, str(result)],
            cwd=checkout, env={"PATH": os.defpath, "HOME": str(home), "TMPDIR": "/tmp",
                              "LANG": "C.UTF-8", "PYTHONIOENCODING": "utf-8"},
            timeout=timeout,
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
    print(json.dumps(response, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
