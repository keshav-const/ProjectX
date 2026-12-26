"""Bound immutable Git archives before extracting or executing any source."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import os
from pathlib import Path, PurePosixPath
import re
import selectors
import signal
import subprocess
import tarfile
import time
import unicodedata

MAX_SNAPSHOT_BYTES = 64 * 1024 * 1024
MAX_MEMBERS = 10_000
DEPENDENCY_FILE = re.compile(
    r"(?:package\.json|package-lock\.json|npm-shrinkwrap\.json|pnpm-lock\.yaml|yarn\.lock|"
    r"pyproject\.toml|poetry\.lock|uv\.lock|Pipfile(?:\.lock)?|requirements(?:[-_.][A-Za-z0-9_-]+)?\.txt)"
)


@dataclass(frozen=True)
class Snapshot:
    path: Path
    manifest: dict

    def extract(self, destination: Path) -> None:
        # The archive lives in an operator-owned temporary directory, not the
        # repository or guest. Validation precedes extraction.
        with tarfile.open(self.path, "r:") as archive:
            archive.extractall(destination, filter="data")


def _canonical(name: str) -> str:
    parts = name.split("/")
    if (
        not name or name.startswith("/") or "\\" in name
        or any(part in ("", ".", "..") or len(part.encode("utf-8")) > 255 for part in parts)
        or len(name.encode("utf-8")) > 1024 or any(ord(ch) < 32 or ord(ch) == 127 for ch in name)
    ):
        raise ValueError("Snapshot contains an unsafe path")
    return unicodedata.normalize("NFC", name).casefold()


def validate_archive(path: Path) -> dict:
    """Reject unsafe types, colliding paths and oversized archives/members."""
    if path.stat().st_size > MAX_SNAPSHOT_BYTES:
        raise ValueError("Snapshot exceeds 64 MiB archive limit")
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    seen: set[str] = set()
    names: dict[str, tuple[str, str]] = {}
    files = total = 0
    locks: list[dict] = []
    with tarfile.open(path, "r:") as archive:
        for index, member in enumerate(archive, 1):
            if index > MAX_MEMBERS:
                raise ValueError("Snapshot contains too many entries")
            if not (member.isfile() or member.isdir()) or member.issparse():
                raise ValueError("Snapshot contains unsupported links or special files")
            if member.size < 0 or (member.isdir() and member.size):
                raise ValueError("Invalid snapshot member size")
            canonical = _canonical(member.name)
            if canonical in seen:
                raise ValueError("Snapshot contains duplicate or colliding paths")
            seen.add(canonical)
            parts = PurePosixPath(member.name).parts
            for i in range(1, len(parts) + 1):
                raw = "/".join(parts[:i])
                key = _canonical(raw)
                kind = "file" if i == len(parts) and member.isfile() else "directory"
                previous = names.setdefault(key, (raw, kind))
                if previous != (raw, kind):
                    raise ValueError("Snapshot contains colliding files or directories")
            if member.isfile():
                files += 1
                total += member.size
                if total > MAX_SNAPSHOT_BYTES:
                    raise ValueError("Snapshot exceeds extracted byte limit")
                if len(parts) == 1 and DEPENDENCY_FILE.fullmatch(member.name):
                    if len(locks) >= 32:
                        raise ValueError("Snapshot contains too many root dependency manifests")
                    with archive.extractfile(member) as stream:
                        locks.append({"path": member.name, "sha256": hashlib.file_digest(stream, "sha256").hexdigest()})
    return {"archive_sha256": digest, "archive_bytes": path.stat().st_size,
            "file_count": files, "file_bytes": total, "dependency_files": sorted(locks, key=lambda x: x["path"])}


def build_snapshot(repo: Path, sha: str, destination: Path, *, timeout: float = 30) -> Snapshot:
    """Stream Git's tar output to an exclusive file; stop before the disk cap."""
    if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", sha):
        raise ValueError("Snapshot requires an immutable commit ID")
    deadline = time.monotonic() + timeout
    process = None
    try:
        with destination.open("xb") as output:
            process = subprocess.Popen(
                ["git", "-C", str(repo), "archive", "--format=tar", sha],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            assert process.stdout is not None
            os.set_blocking(process.stdout.fileno(), False)
            with selectors.DefaultSelector() as selector:
                selector.register(process.stdout, selectors.EVENT_READ)
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise subprocess.TimeoutExpired("git archive", timeout)
                    if not selector.select(min(remaining, 0.1)):
                        continue
                    try:
                        chunk = os.read(process.stdout.fileno(), min(65536, MAX_SNAPSHOT_BYTES - output.tell() + 1))
                    except BlockingIOError:
                        continue
                    if not chunk:
                        break
                    if output.tell() + len(chunk) > MAX_SNAPSHOT_BYTES:
                        raise ValueError("Snapshot exceeds 64 MiB archive limit")
                    output.write(chunk)
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired("git archive", timeout)
                if process.wait(timeout=remaining) != 0:
                    raise ValueError("Git archive failed")
        manifest = validate_archive(destination)
        return Snapshot(destination, manifest)
    finally:
        if process is not None:
            if process.poll() is None:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            process.stdout.close()
            process.wait(timeout=5)
