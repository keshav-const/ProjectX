"""Opt-in live service pipeline on the disposable Phase 2 worker only."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from investigation_service.artifacts import Artifacts
from investigation_service.contracts import JobRequest
from investigation_service.store import Store
from investigation_service.worker import run_worker

IMAGE=os.environ.get("PROJECTX_LIVE_SANDBOX_IMAGE_ID")
@unittest.skipUnless(IMAGE,"dedicated runsc image absent")
class LiveWorkerTests(unittest.TestCase):
    def test_actual_isolated_service_job_both_runtimes(self):
        with tempfile.TemporaryDirectory(prefix="service-live-") as folder:
            root=Path(folder);store=Store(root/"jobs.db")
            for fixture in ("payment-python","payment-typescript"):
                job,_=store.create("synthetic-owner",fixture,JobRequest(fixture=fixture))
                run_worker(root,once=True,sandbox_image_id=IMAGE)
                finished=store.get("synthetic-owner",job.id)
                self.assertEqual((finished.status,finished.verdict),("completed","reproduced"),finished)
                report=json.loads(Artifacts(root).read(finished.artifact_sha256))
                self.assertEqual(report["execution_mode"],"experimental_docker_runsc")
                self.assertEqual(report["sandbox"]["image_id"],IMAGE)
                self.assertEqual(report["sandbox"]["validation"],"experimental_unverified")
                self.assertEqual([o["status"] for o in report["observations"]],["pass","assertion_failed"]*2)
                print("Service verified isolated fixture:",fixture,flush=True)
