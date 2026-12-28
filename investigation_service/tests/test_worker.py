import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from investigator.sandbox import SandboxError
from fastapi.testclient import TestClient
from investigation_service.api import create_app
from investigation_service.auth import issue
from investigation_service.artifacts import Artifacts
from investigation_service.contracts import JobRequest
from investigation_service.store import Store
from investigation_service.worker import run_worker, run_one,worker_lease
from investigation_service.fixtures import execute_fixture

class WorkerTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.secret=b"s"*32
        self.client=TestClient(create_app(self.root,self.secret))
        self.store=Store(self.root/"jobs.db")
        self.headers={"Authorization":"Bearer "+issue(self.secret,"alice"),"Idempotency-Key":"fixture-1"}

    def test_end_to_end_both_runtimes_and_artifact_ownership(self):
        for fixture in ("payment-python","payment-typescript"):
            header={**self.headers,"Idempotency-Key":fixture}
            accepted=self.client.post("/v1/jobs",headers=header,json={"fixture":fixture})
            self.assertEqual(accepted.status_code,202)
            job_id=accepted.json()["id"];path="/v1/jobs/"+job_id
            run_worker(self.root,once=True)
            job=self.client.get(path,headers=header).json()
            self.assertEqual((job["status"],job["verdict"]),("completed","reproduced"))
            evidence=self.client.get(path+"/artifact",headers=header)
            self.assertEqual(evidence.status_code,200)
            self.assertEqual(hashlib.sha256(evidence.content).hexdigest(),job["artifact_sha256"])
            report=evidence.json()
            self.assertEqual([o["status"] for o in report["observations"]],["pass","assertion_failed"]*2)
            self.assertEqual(self.client.get(path+"/artifact",headers={"Authorization":"Bearer "+issue(self.secret,"bob")}).status_code,404)
            (self.root/"artifacts"/(job["artifact_sha256"]+".json")).write_text("corrupt")
            self.assertEqual(self.client.get(path+"/artifact",headers=header).status_code,503)

    def test_worker_lease_recovery_and_failed_execution(self):
        with worker_lease(self.root):
            with self.assertRaises(RuntimeError):
                with worker_lease(self.root):pass
        job,_=self.store.create("alice","interrupt",JobRequest(fixture="payment-python"))
        self.store.claim()
        run_worker(self.root,once=True)
        self.assertEqual(self.store.get("alice",job.id).error_code,"worker_interrupted")
        self.store.retry("alice",job.id)
        def failure(*args): raise ValueError("secret error")
        run_one(self.store,Artifacts(self.root),executor=failure)
        self.assertEqual(self.store.get("alice",job.id).error_code,"execution_failed")

    def test_cancellation_prevents_published_artifact(self):
        job,_=self.store.create("alice","cancel",JobRequest(fixture="payment-python"))
        def cancel(request,check):
            self.store.cancel("alice",job.id)
            self.assertTrue(check())
            return {"verdict":"reproduced"}
        run_one(self.store,Artifacts(self.root),executor=cancel)
        self.assertEqual(self.store.get("alice",job.id).status,"cancelled")
        self.assertEqual(list((self.root/"artifacts").glob("*.json")),[])

    def test_isolation_unavailable_never_claims_or_falls_back(self):
        job,_=self.store.create("alice","isolated",JobRequest(fixture="payment-python"))
        with patch("investigation_service.worker.DockerRunsc",side_effect=SandboxError("missing")):
            with self.assertRaises(SandboxError):run_worker(self.root,once=True,sandbox_image_id="sha256:"+"a"*64)
        self.assertEqual(self.store.get("alice",job.id).status,"queued")

    def test_isolation_error_stops_worker_without_verdict(self):
        job,_=self.store.create("alice","isolation-error",JobRequest(fixture="payment-python"))
        def failure(*args):raise SandboxError("boundary failed")
        with self.assertRaises(SandboxError):run_one(self.store,Artifacts(self.root),executor=failure)
        result=self.store.get("alice",job.id)
        self.assertEqual(result.error_code,"sandbox_unavailable")
        self.assertIsNone(result.verdict)

    def test_changed_isolation_preflight_refusal_fences_worker(self):
        with patch("investigation_service.fixtures.investigate",side_effect=ValueError("profile changed")):
            with self.assertRaises(SandboxError):
                execute_fixture(JobRequest(fixture="payment-python"),lambda:False,sandbox_image_id="sha256:"+"a"*64)
