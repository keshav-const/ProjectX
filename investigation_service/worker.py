"""Separate operator-controlled worker; executes compiled-in fixtures only."""
import argparse
from contextlib import contextmanager
import fcntl
import logging
import os
from pathlib import Path
import signal
import stat
import threading
import time

from .artifacts import Artifacts
from .config import configured_root, private_root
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
    except Exception:
        # Never persist raw exception strings, source, or secrets in job metadata.
        log.error("job_failed id=%s",job_id)
        store.finish(job_id,claim,error_code="execution_failed")
    return True

def run_worker(root: Path, once=False, stop=None):
    root=private_root(root)
    event=stop or threading.Event()
    with worker_lease(root):
        store=Store(root/"jobs.db")
        artifacts=Artifacts(root)
        recovered=store.recover_interrupted()
        log.info("worker_started recovered=%d",recovered)
        while not event.is_set():
            worked=run_one(store,artifacts,event.is_set)
            if once: return
            if not worked: event.wait(0.25)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once",action="store_true")
    args=parser.parse_args()
    logging.basicConfig(level=logging.INFO,format="%(asctime)s %(levelname)s %(message)s")
    event=threading.Event()
    for sig in (signal.SIGTERM,signal.SIGINT): signal.signal(sig,lambda *_:event.set())
    run_worker(configured_root(),args.once,event)

if __name__=="__main__":main()
