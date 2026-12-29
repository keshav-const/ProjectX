import hashlib
import hmac
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from investigation_service.artifacts import Artifacts
from investigation_service.contracts import JobRequest
from investigation_service.github_intake import Grant,Inbox
from investigation_service.index_repository import IndexStore
from investigation_service.retention import retain
from investigation_service.store import Store

class RetentionTests(unittest.TestCase):
    def test_dry_run_and_apply_preserve_referenced_jobs_and_revocation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);store=Store(root/"jobs.db");artifacts=Artifacts(root)
            secret=b"x"*32;grants=[Grant(1,2,"owner/old","alice"),Grant(1,3,"owner/new","alice")]
            inbox=Inbox(store,grants,secret);indexes=IndexStore(inbox,artifacts)
            def intake(repo_id,name,delivery):
                data=json.dumps({"action":"opened","installation":{"id":1},"repository":{"id":repo_id,"full_name":name},
                   "pull_request":{"number":1,"title":"Synthetic","base":{"sha":"a"*40,"repo":{"id":repo_id}},
                                   "head":{"sha":"b"*40,"repo":{"id":repo_id}}}}).encode()
                inbox.accept(data,"sha256="+hmac.digest(secret,data,"sha256").hex(),delivery,"pull_request")
            intake(2,"owner/old","old")
            intake(3,"owner/new","new")
            old=indexes.publish("old","head",{"repository":"owner/old","commit":"b"*40})
            new=indexes.publish("new","head",{"repository":"owner/new","commit":"b"*40})
            orphan=artifacts.put({"orphan":True});fresh=artifacts.put({"fresh":True})
            # Old artifact shares a digest with a completed job; it must survive.
            job,_=store.create("alice","retain-task",JobRequest(fixture="payment-python"))
            claimed,claim,_=store.claim()
            self.assertEqual(claimed,job.id)
            store.finish(job.id,claim,verdict="reproduced",artifact_sha256=old)
            raw=json.dumps({"action":"removed","installation":{"id":1},"repositories_removed":[{"id":2}]}).encode()
            inbox.accept(raw,"sha256="+hmac.digest(secret,raw,"sha256").hex(),"revoke","installation_repositories")
            now=time.time()
            os.utime(artifacts.root/(orphan+".json"),(now-40*86400,now-40*86400))
            with self.assertRaises(ValueError):retain(root,30,apply=True)
            self.assertEqual(retain(root,30,now=now),{"mode":"dry-run","inbox_rows":1,"indexes":1,"unreferenced_artifacts":1})
            self.assertTrue((artifacts.root/(orphan+".json")).exists())
            result=retain(root,30,apply=True,quiesced=True,now=now)
            self.assertEqual(result["unreferenced_artifacts"],1)
            self.assertFalse((artifacts.root/(orphan+".json")).exists())
            for digest in [old,new,fresh]:self.assertTrue((artifacts.root/(digest+".json")).exists())
            with store.connect() as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM github_revocations").fetchone()[0],1)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM github_inbox").fetchone()[0],1)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM repo_indexes").fetchone()[0],1)
            self.assertEqual(store.get("alice",job.id).artifact_sha256,old)
            with self.assertRaises(PermissionError):intake(2,"owner/old","late")

    def test_expired_index_artifact_removed_but_current_job_state_kept(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);store=Store(root/"jobs.db");artifacts=Artifacts(root)
            secret=b"y"*32;inbox=Inbox(store,[Grant(1,2,"owner/repo","alice")],secret)
            raw=b'{"action":"opened","installation":{"id":1},"repository":{"id":2,"full_name":"owner/repo"},"pull_request":{"number":1,"title":"Synthetic","base":{"sha":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","repo":{"id":2}},"head":{"sha":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb","repo":{"id":2}}}}'
            inbox.accept(raw,"sha256="+hmac.digest(secret,raw,"sha256").hex(),"expired","pull_request")
            digest=IndexStore(inbox,artifacts).publish("expired","head",{"repository":"owner/repo","commit":"b"*40})
            now=time.time()
            with store.transaction() as db:db.execute("UPDATE github_inbox SET received_at=?",(now-31*86400,))
            result=retain(root,30,apply=True,quiesced=True,now=now)
            self.assertEqual(result["indexes"],1)
            self.assertFalse((artifacts.root/(digest+".json")).exists())
