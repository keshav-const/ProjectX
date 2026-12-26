"""Fixed runtime adapters; neither model nor repository chooses commands."""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import platform
import re
import shutil
import sys

from .process import run_bounded

HERE = Path(__file__).resolve().parent
PYTHON_TEST_ID = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\.test_[A-Za-z0-9_]+$")
NODE_TEST_ID = re.compile(r"^test_[A-Za-z0-9_]+$")


def validate_selector(name: str, test_id: str) -> None:
    patterns = {"python-unittest": PYTHON_TEST_ID, "node-typescript": NODE_TEST_ID}
    if name not in patterns or not isinstance(test_id, str) or not patterns[name].fullmatch(test_id):
        raise ValueError(f"Invalid {name} test ID; select exactly one witness method or exported function")


def valid_version(name: str, version: object) -> bool:
    if not isinstance(version, str) or len(version) > 64:
        return False
    pattern = r"3\.(\d+)\.\d+" if name == "python-unittest" else r"v(\d+)\.(\d+)\.\d+" if name == "node-typescript" else None
    match = re.fullmatch(pattern, version) if pattern else None
    if not match:
        return False
    # Restrict guest versions to the same supported minimum as the local adapter.
    return int(match[1]) >= 12 if name == "python-unittest" else (int(match[1]), int(match[2])) >= (24, 12)


@dataclass(frozen=True)
class Runtime:
    name: str
    executable: str
    version: str
    harness: Path
    witness_filename: str
    test_pattern: re.Pattern

    def validate(self, test_id: str) -> None:
        validate_selector(self.name, test_id)

    def command(self, checkout: Path, witness: Path, test_id: str, result: Path) -> list[str]:
        self.validate(test_id)
        flags = ["-I"] if self.name == "python-unittest" else []
        return [self.executable, *flags, str(self.harness), str(checkout), str(witness), test_id, str(result)]


def local_runtime(name: str) -> Runtime:
    if name == "python-unittest":
        if sys.version_info < (3, 12):
            raise ValueError("Python 3.12+ is required")
        return Runtime(name, sys.executable, platform.python_version(), HERE / "harness.py",
                       "witness.py", PYTHON_TEST_ID)
    if name == "node-typescript":
        node = shutil.which("node")
        if node is None:
            raise ValueError("Node 24.12+ is required for native TypeScript")
        node = str(Path(node).resolve(strict=True))
        response = run_bounded([node, "--version"], cwd=HERE, env={"PATH": os.defpath}, timeout=5)
        version = response.stdout.strip()
        match = re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)", version)
        if (response.reason != "completed" or response.returncode or not match
                or (int(match[1]), int(match[2])) < (24, 12)):
            raise ValueError("Node 24.12+ is required for native TypeScript")
        return Runtime(name, node, version, HERE / "harness-node.mjs", "witness.mts", NODE_TEST_ID)
    raise ValueError("Unsupported runtime adapter")
