"""CLI entry point for the local ProjectX reproduction engine."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tarfile

from .engine import investigate
from .sandbox import SandboxError


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="ProjectX: reproduce a regression with one trusted runtime witness across two commits.")
    parser.add_argument("--repo", type=Path, required=True, help="Existing local Git repository")
    parser.add_argument("--known-good", required=True, help="Ref/commit expected to pass")
    parser.add_argument("--suspect", required=True, help="Ref/commit suspected to fail")
    parser.add_argument("--witness", type=Path, required=True, help="Trusted standalone witness file")
    parser.add_argument("--test-id", required=True, help="Class.test_method (Python) or test_function (Node)")
    parser.add_argument("--runtime", choices=["python-unittest", "node-typescript"], default="python-unittest")
    parser.add_argument("--sandbox-image-id", help="Experimental, unvalidated Docker/runsc runtime candidate; trusted fixtures only, immutable local sha256 ID")
    parser.add_argument("--sandbox-state-dir", type=Path, help="Private operator-owned durable worker state directory (default ~/.projectx/runsc-worker)")
    parser.add_argument("--dependency-cache", type=Path, help="Operator-preprovisioned SHA-512 .tgz cache, isolated Node only")
    parser.add_argument("--repeats", type=int, default=2)
    parser.add_argument("--timeout", type=float, default=15)
    parser.add_argument("--output", type=Path, required=True, help="New JSON report path (will not overwrite)")
    parser.add_argument("--trust-local-code", action="store_true", help="Acknowledge only trusted repository/witness inputs (required even for experimental candidate)")
    args = parser.parse_args(argv)
    if not args.trust_local_code:
        parser.error("--trust-local-code is required; never run untrusted code through this CLI")
    if args.output.exists():
        parser.error("Output already exists; choose a new report path")
    try:
        report = investigate(args.repo, args.known_good, args.suspect, args.witness, args.test_id,
                             repeats=args.repeats, timeout=args.timeout, trust_local_code=True, runtime_name=args.runtime, sandbox_image_id=args.sandbox_image_id, dependency_cache=args.dependency_cache, sandbox_state_dir=args.sandbox_state_dir)
        with args.output.open("x", encoding="utf-8") as output:
            json.dump(report, output, indent=2)
            output.write("\n")
    except (ValueError, OSError, subprocess.SubprocessError, tarfile.TarError, SandboxError) as exc:
        print(f"Investigation could not start or save: {exc}", file=sys.stderr)
        return 2
    print(f"{report['verdict']}: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
