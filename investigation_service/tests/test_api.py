import tempfile
from pathlib import Path
import unittest
from fastapi.testclient import TestClient
from investigation_service.auth import issue, verify
from investigation_service.api import create_app
SECRET=b"x"*32

class ApiTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.client=TestClient(create_app(Path(tmp.name)/"state",SECRET))
        self.alice={"Authorization":"Bearer "+issue(SECRET,"alice"),"Idempotency-Key":"unique-key"}
        self.bob={"Authorization":"Bearer "+issue(SECRET,"bob"),"Idempotency-Key":"unique-key"}

    def test_auth_and_tamper_and_expiry(self):
        self.assertEqual(self.client.get("/v1/jobs").status_code,401)
        self.assertEqual(self.client.get("/health").status_code,200)
        token=issue(SECRET,"alice",now=100)
        self.assertEqual(verify(SECRET,token,now=101),"alice")
        for bad in (token+"x",issue(b"z"*32,"alice",now=100)):
            with self.assertRaises(ValueError): verify(SECRET,bad,now=101)
        with self.assertRaises(ValueError): verify(SECRET,token,now=161)

    def test_owner_boundary_idempotency_and_contract(self):
        path="/v1/jobs"
        body={"fixture":"payment-python"}
        first=self.client.post(path,headers=self.alice,json=body)
        self.assertEqual(first.status_code,202,first.text)
        job=first.json()
        self.assertNotIn("owner",job)
        self.assertEqual(self.client.post(path,headers=self.alice,json=body).status_code,200)
        self.assertEqual(self.client.post(path,headers=self.alice,json={"fixture":"payment-typescript"}).status_code,409)
        detail=path+"/"+job["id"]
        for suffix in ("","/events"):
            self.assertEqual(self.client.get(detail+suffix,headers=self.bob).status_code,404)
        self.assertEqual(self.client.post(detail+"/cancel",headers=self.bob).status_code,404)
        self.assertEqual(self.client.get(path,headers=self.bob).json(),[])
        self.assertEqual(self.client.post(detail+"/cancel",headers=self.alice).json()["status"],"cancelled")
        self.assertEqual(self.client.post(path,headers=self.alice,json={**body,"repo":"/etc"}).status_code,422)
        self.assertEqual(self.client.post(path,headers=self.alice,json={"fixture":"other"}).status_code,422)
        self.assertEqual(self.client.post(path,headers={**self.alice,"Content-Type":"application/json"},content="x"*4097).status_code,413)


    def test_hosted_intake_only_refuses_all_job_mutations(self):
        with tempfile.TemporaryDirectory() as tmp:
            client=TestClient(create_app(Path(tmp)/"intake",SECRET,intake_only=True))
            self.assertEqual(client.get("/health").json()["execution"],"disabled")
            self.assertEqual(client.post("/v1/jobs",headers=self.alice,json={"fixture":"payment-python"}).status_code,403)
            for action in ("cancel","retry"):
                self.assertEqual(client.post("/v1/jobs/"+"a"*32+"/"+action,headers=self.alice).status_code,403)
            self.assertEqual(client.get("/v1/jobs",headers=self.alice).json(),[])
            self.assertEqual(client.get("/v1/github/inbox",headers=self.alice).json(),[])
            self.assertEqual(client.post("/v1/jobs",json={"fixture":"payment-python"}).status_code,401)
