"""Bounded POSIX subprocess lifecycle. Not a filesystem/network sandbox."""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import selectors
import signal
import subprocess
import time
from typing import BinaryIO, Callable, Literal

OUTPUT_LIMIT = 256 * 1024
TAIL_LIMIT = 12000
StopReason = Literal["completed", "timeout", "cancelled", "output_limit"]


@dataclass(frozen=True)
class ProcessOutcome:
    reason: StopReason
    returncode: int
    stdout: str
    stderr: str
    output_bytes: int


def _kill_group(process: subprocess.Popen) -> None:
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def run_bounded(
    argv: list[str], *, cwd: Path, env: dict[str, str], timeout: float,
    output_limit: int = OUTPUT_LIMIT, cancelled: Callable[[], bool] | None = None,
    stdin: BinaryIO | None = None, tail_limit: int = TAIL_LIMIT,
) -> ProcessOutcome:
    """Drain two pipes without unbounded buffers/files. Kill on budget or cancellation.

    For a Docker client this stops the client, not necessarily the container:
    provider-specific cleanup is required. Detached local processes may escape the
    process group, so this routine is deliberately not a security perimeter.
    """
    if not 0 < timeout <= 180 or not 1 <= output_limit <= 2 * 1024 * 1024:
        raise ValueError("Invalid process time/output budget")
    if not 1 <= tail_limit <= output_limit:
        raise ValueError("Invalid output excerpt budget")
    if cancelled is not None and cancelled():
        return ProcessOutcome("cancelled", -1, "", "", 0)
    deadline = time.monotonic() + timeout
    reason: StopReason = "completed"
    tails = {"stdout": bytearray(), "stderr": bytearray()}
    total = 0
    process = subprocess.Popen(
        argv, cwd=cwd, env=env, stdin=stdin if stdin is not None else subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True,
    )
    assert process.stdout is not None and process.stderr is not None
    try:
        with selectors.DefaultSelector() as selector:
            for stream, key in ((process.stdout, "stdout"), (process.stderr, "stderr")):
                os.set_blocking(stream.fileno(), False)
                selector.register(stream, selectors.EVENT_READ, key)
            leader_exited = False
            while selector.get_map() or process.poll() is None:
                if cancelled is not None and cancelled():
                    reason = "cancelled"
                    break
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    reason = "timeout"
                    break
                if process.poll() is not None and not leader_exited:
                    # Ordinary children must not outlive a completed witness.
                    _kill_group(process)
                    leader_exited = True
                if not selector.get_map():
                    time.sleep(min(remaining, 0.02))
                    continue
                for key, _ in selector.select(min(remaining, 0.05)):
                    try:
                        chunk = os.read(key.fileobj.fileno(), min(8192, output_limit - total + 1))
                    except BlockingIOError:
                        continue
                    if not chunk:
                        selector.unregister(key.fileobj)
                        continue
                    total += len(chunk)
                    tail = tails[key.data]
                    tail.extend(chunk)
                    if len(tail) > tail_limit:
                        del tail[:-tail_limit]
                    if total > output_limit:
                        reason = "output_limit"
                        break
                if reason != "completed":
                    break
    finally:
        _kill_group(process)
        process.stdout.close()
        process.stderr.close()
        process.wait(timeout=5)
    return ProcessOutcome(
        reason, process.returncode,
        tails["stdout"].decode("utf-8", errors="replace"),
        tails["stderr"].decode("utf-8", errors="replace"), total,
    )
