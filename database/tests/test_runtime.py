from concurrent.futures import ThreadPoolExecutor
import hmac
import json
import os
import unittest
from database.migrate import apply_migrations, connect_database
from investigation_service.github_intake import Grant
from investigation_service.postgres_intake import PostgresInbox
from investigation_service.store import Conflict


@unittest.skipUnless(os.getenv("PROJECTX_TEST_DATABASE_URL"), "requires disposable PostgreSQL")
class RuntimeTests(unittest.TestCase):
    def setUp(self):
        from psycopg.conninfo import conninfo_to_dict
        self.dsn = os.environ["PROJECTX_TEST_DATABASE_URL"]
        opts = conninfo_to_dict(self.dsn)
        if opts.get("host") not in ("127.0.0.1","::1") or opts.get("dbname") != "projectx_test":
            raise RuntimeError("Refusing non-test database")
        with connect_database(self.dsn) as db:
            db.execute("DROP SCHEMA IF EXISTS projectx CASCADE")
        apply_migrations(self.dsn)
        with connect_database(self.dsn) as db:
            self.owner, self.other = [str(row[0]) for row in db.execute(
                "INSERT INTO projectx.users(github_id) VALUES(100),(200) RETURNING id")]
            db.execute("INSERT INTO projectx.repositories VALUES(10,'sample/repo')")
            db.execute("INSERT INTO projectx.installation_grants VALUES(20,10,%s)", (self.owner,))
        self.grant = Grant(20,10,"sample/repo",self.owner)
        self.key = b"test" * 10
        self.inbox = PostgresInbox(self.dsn,[self.grant],self.key)
        self.payload = {"action":"opened","installation":{"id":20},
                        "repository":{"id":10,"full_name":"sample/repo"},
                        "issue":{"number":5,"title":"duplicate payment"}}

    def send(self, delivery="d1", payload=None, event="issues"):
        body = json.dumps(payload or self.payload).encode()
        signature = "sha256="+hmac.digest(self.key,body,"sha256").hex()
        return self.inbox.accept(body,signature,delivery,event)

    def test_duplicate_delivery_race_and_restart(self):
        with ThreadPoolExecutor(6) as pool:
            results = list(pool.map(lambda _: self.send(), range(6)))
        self.assertEqual(sum(new for _,new in results),1)
        self.assertFalse(self.send("another-id")[1])
        self.assertEqual(self.inbox.list(self.other),[])
        self.assertEqual(PostgresInbox(self.dsn,[self.grant],None).list(self.owner),[results[0][0]])
        self.payload["issue"]["number"] += 1
        with self.assertRaises(Conflict):
            self.send()
        self.send("d2")
        with self.assertRaises(Conflict):
            self.send("d1")

    def test_revocations_and_denial(self):
        with self.assertRaises(PermissionError):
            self.inbox.accept(b"{}","invalid","d1","issues")
        self.send()
        for event, payload in [
            ("installation_repositories",{"action":"removed","repositories_removed":[{"id":10}]}),
            ("installation",{"action":"suspend"})]:
            payload["installation"] = {"id":20}
            self.assertTrue(self.send("revoked",payload,event)[1])
            self.assertFalse(self.send("revoked",payload,event)[1])
            self.assertEqual(self.inbox.list(self.owner),[])
            with self.assertRaises(PermissionError):
                self.send()

    def test_database_and_configuration_must_agree(self):
        self.inbox = PostgresInbox(self.dsn,[Grant(20,10,"sample/repo",self.other)],self.key)
        with self.assertRaises(PermissionError):
            self.send()

    def queue(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from investigation_service.postgres_jobs import PostgresJobs
        from investigation_service.artifacts import Artifacts
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        return PostgresJobs(self.dsn,Artifacts(Path(folder.name)))

    def test_queue_race_scope_fencing_and_events(self):
        from investigation_service.contracts import JobRequest
        from investigation_service.store import NotFound
        queue = self.queue()
        request = JobRequest(fixture="payment-python")
        with ThreadPoolExecutor(6) as pool:
            results = list(pool.map(lambda _:queue.create(self.owner,"unique-key",request),range(6)))
            self.assertEqual(sum(created for _,created in results),1)
            claims = list(filter(None,pool.map(lambda _:queue.claim(),range(6))))
        self.assertEqual(len(claims),1)
        job, token, spec = claims[0]
        self.assertEqual(spec,request)
        self.assertEqual(queue.list(self.other),[])
        for action in (queue.cancel,queue.get,queue.retry,queue.events):
            with self.assertRaises(NotFound):
                action(self.other,job)
        self.assertEqual(queue.recover_interrupted(),0)
        with connect_database(self.dsn) as db:
            db.execute("UPDATE projectx.jobs SET lease_until=now()-interval '1 second'")
        self.assertTrue(queue.cancelled(job,token))
        with self.assertRaises(Conflict):
            queue.finish(job,token,error_code="stale")
        self.assertEqual(queue.recover_interrupted(),1)
        queue.retry(self.owner,job)
        _,second,_ = queue.claim()
        with self.assertRaises(Conflict):
            queue.finish(job,token,error_code="stale")
        digest = queue.artifacts.put({"verdict":"inconclusive"})
        with self.assertRaises(ValueError):
            queue.finish(job,second,verdict="reproduced",artifact_sha256=digest)
        queue.finish(job,second,verdict="inconclusive",artifact_sha256=digest)
        self.assertEqual(queue.get(self.owner,job).artifact_sha256,digest)
        events = queue.events(self.owner,job)
        self.assertEqual([e.kind for e in events],["submitted","claimed","interrupted","retry_queued","claimed","completed"])
        self.assertEqual(queue.events(self.owner,job,events[-2].sequence),events[-1:])

    def test_cancel_and_capacity(self):
        from investigation_service.contracts import JobRequest
        queue = self.queue()
        request = JobRequest(fixture="payment-python")
        jobs = [queue.create(self.owner,f"sample-{i:03}",request)[0] for i in range(5)]
        with self.assertRaises(Conflict):
            queue.create(self.owner,"overflow",request)
        job,token,_ = queue.claim()
        self.assertTrue(queue.cancel(self.owner,job).cancel_requested)
        self.assertTrue(queue.cancelled(job,token))
        self.assertEqual(queue.finish(job,token,error_code="stopped").status,"cancelled")
        self.assertEqual(queue.cancel(self.owner,jobs[-1].id).status,"cancelled")
        with self.assertRaises(Conflict):
            queue.create(self.owner,"sample-000",JobRequest(fixture="payment-typescript"))

    def test_worker_runs_real_trusted_fixture(self):
        from investigation_service.worker import run_one
        from investigation_service.contracts import JobRequest
        queue = self.queue()
        job,_ = queue.create(self.owner,"real-demo",JobRequest(fixture="payment-python"))
        self.assertTrue(run_one(queue,queue.artifacts))
        result = queue.get(self.owner,job.id)
        self.assertEqual((result.status,result.verdict),("completed","reproduced"))
        self.assertEqual(json.loads(queue.artifacts.read(result.artifact_sha256))["verdict"],result.verdict)

    def test_signed_http_restart_and_job_api(self):
        from fastapi.testclient import TestClient
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from investigation_service.api import create_app
        from investigation_service.auth import issue
        secret = b"a"*40
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            def client(limited=True):
                return TestClient(create_app(root,secret,github_grants=[self.grant],
                    webhook_secret=self.key,intake_only=limited,postgres_dsn=self.dsn))
            owner = {"Authorization":"Bearer "+issue(secret,self.owner),"Idempotency-Key":"test-key"}
            other = {"Authorization":"Bearer "+issue(secret,self.other)}
            body = json.dumps(self.payload).encode()
            headers = {"X-Hub-Signature-256":"sha256="+hmac.digest(self.key,body,"sha256").hex(),
                       "X-GitHub-Delivery":"delivery","X-GitHub-Event":"issues"}
            for fresh in [True,False]:
                api = client()
                res = api.post("/v1/github/webhook",headers=headers,content=body)
                self.assertEqual(res.json(),{"accepted":True,"new":fresh})
                self.assertEqual(api.post("/v1/github/webhook",headers=headers,content=body+b" ").status_code,403)
                self.assertEqual(api.get("/v1/github/inbox",headers=other).json(),[])
                self.assertEqual(len(api.get("/v1/github/inbox",headers=owner).json()),1)
            self.assertEqual(api.post("/v1/jobs",headers=owner,json={"fixture":"payment-python"}).status_code,403)
            job=client(False).post("/v1/jobs",headers=owner,json={"fixture":"payment-python"}).json()
            self.assertEqual(client(False).get("/v1/jobs/"+job["id"],headers=owner).json(),job)
            self.assertEqual(api.get("/v1/jobs/"+job["id"],headers=owner).status_code,404)
            self.assertFalse((root/"jobs.db").exists())
            with self.assertRaises(ValueError):
                create_app(root,secret)

    def test_pinned_index_scope_and_revocation(self):
        from investigation_service.postgres_intake import PostgresIndexes
        from investigation_service.store import NotFound
        from investigation_service.github_source import SourceSnapshot, SourceFile
        from investigation_service.repo_index import build_index
        pr = dict(self.payload["issue"],base={"repo":{"id":10},"sha":"a"*40},
                  head={"repo":{"id":10},"sha":"b"*40})
        self.send("pr",dict(self.payload,pull_request=pr),"pull_request")
        indexes=PostgresIndexes(self.inbox,self.queue().artifacts)
        snapshot=SourceSnapshot("sample/repo","b"*40,"c"*40,
            (SourceFile("demo.py","d"*40,"def total(): return 42\n"),),0)
        index=build_index(snapshot)
        with self.assertRaises(ValueError):
            indexes.publish("pr","base",index)
        digest=indexes.publish("pr","head",index)
        self.assertEqual(indexes.context(self.owner,"pr","head","total")["index_sha256"],digest)
        with self.assertRaises(NotFound):
            indexes.context(self.other,"pr","head","total")
        self.send("remove",{"action":"deleted","installation":{"id":20}},"installation")
        with self.assertRaises(NotFound):
            indexes.context(self.owner,"pr","head","total")
