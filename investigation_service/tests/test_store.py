import tempfile
from pathlib import Path
import unittest
from concurrent.futures import ThreadPoolExecutor
from investigation_service.contracts import JobRequest
from investigation_service.store import Store, NotFound, Conflict

class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"jobs.db"
        self.store=Store(self.path)
        self.req=JobRequest(fixture="payment-python")

    def test_idempotency_and_ownership(self):
        a,created=self.store.create("alice","abc",self.req)
        self.assertTrue(created)
        self.assertEqual(self.store.create("alice","abc",self.req),(a,False))
        with self.assertRaises(Conflict):
            self.store.create("alice","abc",JobRequest(fixture="payment-typescript"))
        with self.assertRaises(NotFound): self.store.get("bob",a.id)
        with self.assertRaises(NotFound): self.store.events("bob",a.id)
        self.assertEqual(self.store.list("bob"),[])
        self.assertEqual(Store(self.path).get("alice",a.id),a)

    def test_atomic_claim_retry_and_fencing(self):
        job,_=self.store.create("alice","a",self.req)
        with ThreadPoolExecutor(max_workers=8) as pool:
            claims=list(pool.map(lambda _:self.store.claim(),range(8)))
        job_id,claim,req=next(c for c in claims if c)
        self.assertEqual(sum(c is not None for c in claims),1)
        self.assertEqual(req,self.req)
        with self.assertRaises(ValueError): self.store.finish(job_id,claim,verdict="reproduced",artifact_sha256="invalid")
        self.store.finish(job_id,claim,error_code="test_error")
        self.store.retry("alice",job.id)
        _,claim2,_=self.store.claim()
        with self.assertRaises(Conflict): self.store.finish(job_id,claim,error_code="stale")
        result=self.store.finish(job_id,claim2,verdict="inconclusive",artifact_sha256="a"*64)
        self.assertEqual((result.status,result.verdict,result.attempt),("completed","inconclusive",2))
        self.assertEqual([x.kind for x in self.store.events("alice",job.id)],["submitted","claimed","failed","retry_queued","claimed","completed"])

    def test_cancel_and_recovery(self):
        a,_=self.store.create("alice","a",self.req)
        self.assertEqual(self.store.cancel("alice",a.id).status,"cancelled")
        b,_=self.store.create("alice","b",self.req)
        _,claim,_=self.store.claim()
        self.store.cancel("alice",b.id)
        self.assertTrue(self.store.cancelled(b.id,claim))
        self.assertEqual(self.store.finish(b.id,claim,verdict="reproduced",artifact_sha256="b"*64).status,"cancelled")
        c,_=self.store.create("alice","c",self.req)
        self.store.claim()
        self.assertEqual(Store(self.path).recover_interrupted(),1)
        self.assertEqual(self.store.get("alice",c.id).error_code,"worker_interrupted")

    def test_capacity_and_max_attempts(self):
        jobs=[self.store.create("alice",str(i),self.req)[0] for i in range(5)]
        with self.assertRaises(Conflict): self.store.create("alice","overflow",self.req)
        for job in jobs[1:]: self.store.cancel("alice",job.id)
        for i in range(3):
            job_id,claim,_=self.store.claim()
            self.store.finish(job_id,claim,error_code="error")
            if i<2:self.store.retry("alice",job_id)
        with self.assertRaises(Conflict): self.store.retry("alice",jobs[0].id)
