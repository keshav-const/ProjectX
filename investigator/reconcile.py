"""Operator-only recovery for a dedicated worker's durable pending record."""
import argparse
import json
from pathlib import Path
import sys

from .sandbox import DockerRunsc, SandboxError
from .worker_state import WorkerJournal, WorkerStateError


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", type=Path, default=Path.home() / ".projectx" / "runsc-worker")
    parser.add_argument("--apply", action="store_true", help="Remove only verified journaled ProjectX container")
    parser.add_argument("--confirm-daemon-quiescent", action="store_true", help="Operator confirms scheduling stopped and daemon-side creation requests settled")
    args = parser.parse_args(argv)
    if args.apply and not args.confirm_daemon_quiescent:
        parser.error("--apply requires --confirm-daemon-quiescent")
    try:
        # Read profile from the private journal. Release the lease, then the
        # provider reacquires and rechecks identity before doing anything.
        with WorkerJournal(args.state_dir).locked() as journal:
            pending = journal.pending()
        if pending is None:
            print(json.dumps({"status": "clean"}))
            return 0
        provider = DockerRunsc(pending.image_id, pending.runtime_name, state_dir=args.state_dir)
        print(json.dumps(provider.reconcile(apply=args.apply, confirm_daemon_quiescent=args.confirm_daemon_quiescent)))
        return 0
    except (SandboxError, WorkerStateError, OSError, ValueError) as exc:
        print(f"Worker recovery refused: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
