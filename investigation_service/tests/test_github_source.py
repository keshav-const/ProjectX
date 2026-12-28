import base64
import hashlib
import json
import unittest
from unittest.mock import patch
import httpx
from investigation_service.github_source import GitHubSource
from investigation_service.github_intake import Grant

class GitHubSourceTests(unittest.TestCase):
    def setUp(self):
        self.grant=Grant(12,34,"owner/repo","alice")
        self.commit="a"*40;self.tree="b"*40;self.data=b"def total(): return 1\n";self.sha=hashlib.sha1(f"blob {len(self.data)}\0".encode()+self.data).hexdigest()
        self.truncated=False;self.corrupt=False
        self.requests=[]
        self.client=httpx.Client(transport=httpx.MockTransport(self.handle))
        self.addCleanup(self.client.close)
        self.source=GitHubSource(self.client,"app",b"test")

    def handle(self,request):
        self.requests.append(request)
        self.assertEqual(request.url.host,"api.github.com")
        path=request.url.path
        if path=="/app/installations/12/access_tokens":
            self.assertEqual(json.loads(request.content),{"repository_ids":[34],"permissions":{"contents":"read"}})
            return httpx.Response(201,json={"token":"installation","permissions":{"contents":"read","metadata":"read"}})
        self.assertEqual(request.headers["Authorization"],"Bearer installation")
        if path=="/repos/owner/repo": return httpx.Response(200,json={"id":34,"full_name":"owner/repo"})
        if path.endswith("/commits/"+self.commit):return httpx.Response(200,json={"sha":self.commit,"tree":{"sha":self.tree}})
        if path.endswith("/trees/"+self.tree):return httpx.Response(200,json={"sha":self.tree,"truncated":self.truncated,"tree":[{"path":"billing.py","mode":"100644","type":"blob","sha":self.sha,"size":len(self.data)}]})
        if path.endswith("/blobs/"+self.sha):
            data=self.data if not self.corrupt else b"x"*len(self.data)
            return httpx.Response(200,json={"sha":self.sha,"size":len(data),"encoding":"base64","content":base64.b64encode(data).decode()})
        return httpx.Response(404)

    @patch("investigation_service.github_source.app_assertion",return_value="app-jwt")
    def test_pinned_verified_blob_and_scoped_token(self,_):
        snapshot=self.source.acquire(self.grant,self.commit)
        self.assertEqual(snapshot.commit,self.commit)
        self.assertEqual(snapshot.files[0].source,self.data.decode())
        with self.assertRaises(ValueError):self.source.acquire(self.grant,"main")

    @patch("investigation_service.github_source.app_assertion",return_value="app-jwt")
    def test_truncated_and_corrupt_refused(self,_):
        self.truncated=True
        with self.assertRaisesRegex(ValueError,"Tree"):self.source.acquire(self.grant,self.commit)
        self.truncated=False;self.corrupt=True
        with self.assertRaisesRegex(ValueError,"blob content"):self.source.acquire(self.grant,self.commit)
