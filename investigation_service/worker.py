"""Separate operator-controlled worker; executes compiled-in fixtures only."""
import argparse
from contextlib import contextmanager
import fcntl
from functools import partial
import tempfile
import logging
import os
from pathlib import Path
import signal
import stat
import threading
import time

from investigator.sandbox import DockerRunsc, SandboxError, SandboxCleanupError
from .artifacts import Artifacts
from .config import bind_storage, configured_root, private_root
from .fixtures import execute_fixture
from .store import Store

log=logging.getLogger(__name__)

@contextmanager
def worker_lease(root: Path):
    fd=os.open(root/"worker.lock",os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    try:
        info=os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or stat.S_IMODE(info.st_mode)&0o077:
            raise ValueError("Invalid private worker lock")
        try: fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: raise RuntimeError("Worker already leased") from None
        yield
    finally: os.close(fd)

def run_one(store: Store, artifacts: Artifacts, stop=lambda:False, executor=execute_fixture):
    claimed=store.claim()
    if claimed is None: return False
    job_id,claim,request=claimed
    started=time.monotonic()
    def cancelled(): return stop() or store.cancelled(job_id,claim)
    try:
        if cancelled():
            store.finish(job_id,claim,error_code="worker_stopped")
        else:
            report=executor(request,cancelled)
            if cancelled(): store.finish(job_id,claim,error_code="worker_stopped")
            else:
                digest=artifacts.put(report)
                store.finish(job_id,claim,verdict=report["verdict"],artifact_sha256=digest)
        log.info("job_finished id=%s elapsed_ms=%d",job_id,(time.monotonic()-started)*1000)
    except SandboxError:
        # A failed isolation/cleanup boundary must stop the worker, not loop
        # into another execution or fall back to local.
        store.finish(job_id,claim,error_code="sandbox_unavailable")
        log.error("worker_quarantined id=%s",job_id)
        raise
    except Exception:
        # Never persist raw exception strings, source, or secrets in job metadata.
        log.error("job_failed id=%s",job_id)
        store.finish(job_id,claim,error_code="execution_failed")
    return True

def run_worker(root: Path, once=False, stop=None, *, sandbox_image_id=None, sandbox_state_dir=None):
    root=private_root(root)
    event=stop or threading.Event()
    with worker_lease(root):
        if os.getenv("PROJECTX_INTAKE_ONLY") == "1":
            raise ValueError("Intake-only profile cannot start a worker")
        artifacts=Artifacts(root)
        backend=os.getenv("PROJECTX_PERSISTENCE","legacy")
        bind_storage(root,backend=="postgres")
        if backend=="postgres":
            from .postgres_jobs import PostgresJobs
            store=PostgresJobs(os.environ["PROJECTX_WORKER_DATABASE_URL"],artifacts)
        elif backend=="legacy":
            store=Store(root/"jobs.db")
        else:
            raise ValueError("Unknown worker persistence backend")
        if sandbox_state_dir is not None and sandbox_image_id is None:
            raise ValueError("Sandbox state directory requires isolated worker")
        executor=execute_fixture
        if sandbox_image_id is not None:
            provider=DockerRunsc(sandbox_image_id,state_dir=sandbox_state_dir)
            with provider.journal.locked() as journal:
                if journal.pending() is not None:raise SandboxCleanupError("Worker requires operator reconciliation")
                with tempfile.TemporaryDirectory(prefix="projectx-worker-preflight-") as folder:
                    provider._preflight(Path(folder))
            executor=partial(execute_fixture,sandbox_image_id=sandbox_image_id,sandbox_state_dir=sandbox_state_dir)
        recovered=store.recover_interrupted()
        log.info("worker_started recovered=%d",recovered)
        next_recovery=time.monotonic()+30
        while not event.is_set():
            if backend=="postgres" and time.monotonic()>=next_recovery:
                store.recover_interrupted()
                next_recovery=time.monotonic()+30
            worked=run_one(store,artifacts,event.is_set,executor=executor)
            if once: return
            if not worked: event.wait(2 if backend=="postgres" else 0.25)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once",action="store_true")
    args=parser.parse_args()
    logging.basicConfig(level=logging.INFO,format="%(asctime)s %(levelname)s %(message)s")
    event=threading.Event()
    for sig in (signal.SIGTERM,signal.SIGINT): signal.signal(sig,lambda *_:event.set())
    state=os.environ.get("PROJECTX_SERVICE_SANDBOX_STATE_DIR")
    run_worker(configured_root(),args.once,event,sandbox_image_id=os.environ.get("PROJECTX_SERVICE_SANDBOX_IMAGE_ID") or None,
               sandbox_state_dir=Path(state) if state else None)

if __name__=="__main__":main()
