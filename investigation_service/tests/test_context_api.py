import hashlib
import hmac
import json
from pathlib import Path
import tempfile
import unittest
from fastapi.testclient import TestClient
from investigation_service.api import create_app
from investigation_service.auth import issue
from investigation_service.artifacts import Artifacts
from investigation_service.github_intake import Grant,Inbox
from investigation_service.github_source import SourceFile,SourceSnapshot
from investigation_service.index_repository import IndexStore
from investigation_service.repo_index import build_index
from investigation_service.store import Store
from investigation_service.worker import run_worker

class ContextTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.secret=b"x"*32;self.web=b"y"*32
        self.grant=Grant(1,2,"owner/repo","alice")
        self.client=TestClient(create_app(self.root,self.secret,github_grants=[self.grant],webhook_secret=self.web))
        self.alice={"Authorization":"Bearer "+issue(self.secret,"alice"),"Idempotency-Key":"context-1"}
        self.bob={"Authorization":"Bearer "+issue(self.secret,"bob")}
        self.inbox=Inbox(Store(self.root/"jobs.db"),[self.grant],self.web)
        self.indexes=IndexStore(self.inbox,Artifacts(self.root))

    def test_index_owner_revision_and_revoked_grant(self):
        data=json.dumps({"action":"opened","installation":{"id":1},"repository":{"id":2,"full_name":"owner/repo"},
                         "pull_request":{"number":1,"title":"Bug","base":{"sha":"a"*40,"repo":{"id":2}},
                                         "head":{"sha":"b"*40,"repo":{"id":2}}}}).encode()
        self.inbox.accept(data,"sha256="+hmac.digest(self.web,data,"sha256").hex(),"delivery","pull_request")
        index=build_index(SourceSnapshot("owner/repo","b"*40,"c"*40,(SourceFile("billing.py","d"*40,"def total(): return 1\n"),),0))
        with self.assertRaises(ValueError):self.indexes.publish("delivery","base",index)
        digest=self.indexes.publish("delivery","head",index)
        path="/v1/github/inbox/delivery/context?q=total"
        result=self.client.get(path,headers=self.alice)
        self.assertEqual(result.status_code,200,result.text)
        self.assertEqual(result.json()["index_sha256"],digest)
        self.assertEqual(result.json()["matches"][0]["symbol"],"total")
        self.assertEqual(self.client.get(path,headers=self.bob).status_code,404)
        revoked=TestClient(create_app(self.root,self.secret))
        self.assertEqual(revoked.get(path,headers=self.alice).status_code,404)
        self.assertEqual(revoked.get("/v1/github/inbox",headers=self.alice).json(),[])
        # A signed revocation invalidates already-indexed context on a live API
        # and remains effective after restarting with the old configured grant.
        raw=json.dumps({"action":"deleted","installation":{"id":1}}).encode()
        result=self.client.post("/v1/github/webhook",content=raw,headers={
            "X-Hub-Signature-256":"sha256="+hmac.digest(self.web,raw,"sha256").hex(),
            "X-GitHub-Delivery":"deleted","X-GitHub-Event":"installation"})
        self.assertEqual(result.status_code,202)
        self.assertEqual(self.client.get(path,headers=self.alice).status_code,404)
        self.assertEqual(self.client.get("/v1/github/inbox",headers=self.alice).json(),[])
        restarted=TestClient(create_app(self.root,self.secret,github_grants=[self.grant],webhook_secret=self.web))
        self.assertEqual(restarted.get(path,headers=self.alice).status_code,404)
        with self.assertRaises(PermissionError):self.indexes.publish("delivery","head",index)

    def test_sse_terminal_and_cursor(self):
        job=self.client.post("/v1/jobs",headers=self.alice,json={"fixture":"payment-python"}).json()
        run_worker(self.root,once=True)
        path="/v1/jobs/"+job["id"]+"/stream"
        self.assertEqual(self.client.get(path,headers=self.bob).status_code,404)
        result=self.client.get(path,headers=self.alice)
        self.assertEqual(result.status_code,200)
        self.assertIn("event: transition",result.text)
        self.assertIn("event: terminal",result.text)
        events=self.client.get("/v1/jobs/"+job["id"]+"/events",headers=self.alice).json()
        result=self.client.get(path,headers={**self.alice,"Last-Event-ID":str(events[-1]["sequence"])})
        self.assertNotIn("event: transition",result.text)
        self.assertIn("event: terminal",result.text)
