"""Controller-owned durable single-worker lease and pending container journal."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, asdict
import fcntl
import json
import os
from pathlib import Path
import re
import stat
import tempfile

from .sandbox_policy import CONTAINER_NAME, IMAGE_ID, PROFILE_IDS


class WorkerStateError(RuntimeError):
    """Worker must not schedule until its pending state is resolved."""


@dataclass(frozen=True)
class PendingContainer:
    name: str
    image_id: str
    runtime_name: str
    daemon_id: str
    container_id: str | None = None

    def __post_init__(self):
        if (not isinstance(self.name, str) or not CONTAINER_NAME.fullmatch(self.name)
                or not isinstance(self.image_id, str) or not IMAGE_ID.fullmatch(self.image_id)
                or self.runtime_name not in PROFILE_IDS
                or not isinstance(self.daemon_id, str) or not 0 < len(self.daemon_id) <= 256
                or any(ord(ch) < 32 for ch in self.daemon_id)
                or (self.container_id is not None and (not isinstance(self.container_id, str)
                    or not re.fullmatch(r"[0-9a-f]{64}", self.container_id)))):
            raise WorkerStateError("Invalid pending container record")


class WorkerJournal:
    def __init__(self, directory: Path):
        self.directory = directory.expanduser().absolute()
        self._dir_fd = None

    def _require_lock(self):
        if self._dir_fd is None:
            raise WorkerStateError("Worker journal must be locked")

    @contextmanager
    def locked(self):
        if self._dir_fd is not None:
            raise WorkerStateError("Worker journal is already locked")
        self.directory.mkdir(parents=True, mode=0o700, exist_ok=True)
        directory_fd = os.open(self.directory, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
        lock_fd = None
        try:
            info = os.fstat(directory_fd)
            if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
                raise WorkerStateError("Worker state directory must be private and owned by the operator")
            lock_fd = os.open("lease.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600, dir_fd=directory_fd)
            info = os.fstat(lock_fd)
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
                raise WorkerStateError("Worker lease must be a private regular file")
            try:
                fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise WorkerStateError("Worker is already leased by another controller") from exc
            self._dir_fd = directory_fd
            yield self
        finally:
            self._dir_fd = None
            if lock_fd is not None:
                os.close(lock_fd)
            os.close(directory_fd)

    def pending(self) -> PendingContainer | None:
        self._require_lock()
        try:
            fd = os.open("pending.json", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=self._dir_fd)
        except FileNotFoundError:
            return None
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
                raise WorkerStateError("Pending record must be a private regular file")
            data = stream.read(8193)
        if len(data) > 8192:
            raise WorkerStateError("Oversized worker state")
        try:
            return PendingContainer(**json.loads(data))
        except (ValueError, TypeError) as exc:
            raise WorkerStateError("Malformed pending worker state; quarantine worker") from exc

    def _store(self, record: PendingContainer):
        self._require_lock()
        # Atomic replace and fsync both file and directory before allowing
        # creation/start. Journal stays on the controller, never in a guest.
        fd, name = tempfile.mkstemp(prefix=".pending-", dir=self.directory)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(asdict(record), stream, sort_keys=True)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(Path(name).name, "pending.json", src_dir_fd=self._dir_fd, dst_dir_fd=self._dir_fd)
            os.fsync(self._dir_fd)
        finally:
            Path(name).unlink(missing_ok=True)

    def begin(self, record: PendingContainer):
        if self.pending() is not None:
            raise WorkerStateError("Pending container requires reconciliation; quarantine worker")
        self._store(record)

    def mark_created(self, container_id: str):
        record = self.pending()
        if record is None or record.container_id is not None:
            raise WorkerStateError("Worker has no unconfirmed pending creation")
        self._store(PendingContainer(record.name, record.image_id, record.runtime_name, record.daemon_id, container_id))

    def clear(self):
        self._require_lock()
        os.unlink("pending.json", dir_fd=self._dir_fd)
        os.fsync(self._dir_fd)
