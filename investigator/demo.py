"""Generate a real evidence report against a tiny original synthetic repository."""

import argparse
import json
from pathlib import Path
import subprocess
import tempfile

from .engine import investigate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new report path; existing reports are not overwritten")
    with tempfile.TemporaryDirectory(prefix="projectx-demo-") as temp:
        root = Path(temp)
        repo = root / "fixture"
        repo.mkdir()

        def git(*params):
            return subprocess.run(["git", "-C", str(repo), *params],
                                  check=True, capture_output=True, text=True).stdout.strip()

        def commit(source):
            (repo / "payments.py").write_text(source, encoding="utf-8")
            git("add", "payments.py")
            git("commit", "-qm", "Synthetic demo revision")
            return git("rev-parse", "HEAD")

        git("init", "-q")
        git("config", "user.name", "Synthetic ProjectX fixture")
        git("config", "user.email", "fixture@example.invalid")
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
        # Both the commits and the witness are created here from fixed source.
        report = investigate(repo, good, bad, witness, "PaymentTest.test_duplicate_payment",
                             trust_local_code=True)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8") as target:
            json.dump(report, target, indent=2)
            target.write("\n")
        print(f"{report['verdict']}: {args.output}")


if __name__ == "__main__":
    main()
