import hashlib
import hmac
import json
from pathlib import Path
import tempfile
import unittest
from fastapi.testclient import TestClient
from investigation_service.api import create_app
from investigation_service.auth import issue
from investigation_service.github_intake import Grant

class IntakeTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.secret=b"w"*32;self.bridge=b"b"*32
        self.client=TestClient(create_app(Path(tmp.name),self.bridge,github_grants=[Grant(12,34,"owner/repo","alice")],webhook_secret=self.secret))
        self.body={"action":"opened","installation":{"id":12},"repository":{"id":34,"full_name":"owner/repo"},
                   "pull_request":{"number":1,"title":"Regression","base":{"sha":"a"*40,"repo":{"id":34}},
                                   "head":{"sha":"b"*40,"repo":{"id":34}}}}

    def send(self,body,delivery="delivery-1",valid=True,event="pull_request"):
        raw=json.dumps(body).encode()
        signature="sha256="+hmac.new(self.secret,raw,hashlib.sha256).hexdigest() if valid else "invalid"
        return self.client.post("/v1/github/webhook",content=raw,headers={"X-Hub-Signature-256":signature,"X-GitHub-Delivery":delivery,"X-GitHub-Event":event})

    def test_signed_owner_and_replay(self):
        self.assertEqual(self.send(self.body,valid=False).status_code,403)
        result=self.send(self.body)
        self.assertEqual(result.status_code,202,result.text)
        self.assertEqual(result.json(),{"accepted":True,"new":True})
        self.assertFalse(self.send(self.body,"other-id").json()["new"])
        alice={"Authorization":"Bearer "+issue(self.bridge,"alice")}
        bob={"Authorization":"Bearer "+issue(self.bridge,"bob")}
        items=self.client.get("/v1/github/inbox",headers=alice).json()
        self.assertEqual(len(items),1)
        self.assertEqual(items[0]["head_sha"],"b"*40)
        self.assertEqual(self.client.get("/v1/github/inbox",headers=bob).json(),[])
        self.assertEqual(self.client.get("/v1/jobs",headers=alice).json(),[])

    def test_unapproved_fork_and_issue(self):
        self.assertEqual(self.send({**self.body,"installation":{"id":13}}).status_code,403)
        self.body["pull_request"]["head"]["repo"]["id"]=35
        self.assertEqual(self.send(self.body).status_code,422)
        issue={**self.body,"issue":{"number":2,"title":"Bug report"}}
        self.assertTrue(self.send(issue,event="issues").json()["new"])
