"""Generate a real evidence report against a tiny original synthetic repository."""

import argparse
import json
from pathlib import Path
import subprocess
import tempfile

from .engine import investigate
from .sandbox import SandboxError


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--runtime", choices=["python-unittest", "node-typescript"], default="python-unittest")
    parser.add_argument("--sandbox-image-id", help="Experimental dedicated Docker/runsc worker (Python fixture only)")
    args = parser.parse_args()
    if args.sandbox_image_id and args.runtime != "python-unittest":
        parser.error("Experimental candidate supports Python only")
    if args.output.exists():
        parser.error("Choose a new report path; existing reports are not overwritten")
    with tempfile.TemporaryDirectory(prefix="projectx-demo-") as temp:
        root = Path(temp)
        repo = root / "fixture"
        repo.mkdir()

        def git(*params):
            return subprocess.run(["git", "-C", str(repo), *params],
                                  check=True, capture_output=True, text=True).stdout.strip()

        source_name = "payments.py" if args.runtime == "python-unittest" else "payments.mts"

        def commit(source):
            (repo / source_name).write_text(source, encoding="utf-8")
            git("add", source_name)
            git("commit", "-qm", "Synthetic demo revision")
            return git("rev-parse", "HEAD")

        git("init", "-q")
        git("config", "user.name", "Synthetic ProjectX fixture")
        git("config", "user.email", "fixture@example.invalid")
        if args.runtime == "python-unittest":
            good = commit("def total(records):\n    return sum(dict(records).values())\n")
            bad = commit("def total(records):\n    return sum(amount for _, amount in records)\n")
            witness = root / "witness.py"
            witness.write_text(
                "import unittest\nfrom payments import total\n"
                "class PaymentTest(unittest.TestCase):\n"
                "    def test_duplicate_payment(self):\n"
                "        self.assertEqual(total([('id-1', 500), ('id-1', 500), ('id-2', 500)]), 1000)\n",
                encoding="utf-8",
            )
            test_id = "PaymentTest.test_duplicate_payment"
        else:
            good = commit("export function total(records: [string, number][]) { return [...new Map(records).values()].reduce((a,b)=>a+b,0); }")
            bad = commit("export function total(records: [string, number][]) { return records.reduce((a,r)=>a+r[1],0); }")
            witness = root / "witness.mts"
            witness.write_text(
                "import assert from 'node:assert/strict';\n"
                "import { total } from './checkout/payments.mts';\n"
                "export async function test_duplicate_payment() { assert.equal(total([['id-1',500],['id-1',500],['id-2',500]]), 1000); }\n",
                encoding="utf-8",
            )
            test_id = "test_duplicate_payment"
        # Both commits and witness are fixed, trusted synthetic code.
        try:
            report = investigate(repo, good, bad, witness, test_id, trust_local_code=True,
                                 runtime_name=args.runtime, sandbox_image_id=args.sandbox_image_id)
        except (ValueError, OSError, subprocess.SubprocessError, SandboxError) as exc:
            parser.error(str(exc))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8") as target:
            json.dump(report, target, indent=2)
            target.write("\n")
        print(f"{report['verdict']}: {args.output}")


if __name__ == "__main__":
    main()
