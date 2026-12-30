import base64
import hashlib
import json
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
import httpx
from investigation_service.github_source import GitHubSource,GitHubSourcePolicyError,MAX_INSTALLATION_TOKEN_BYTES,app_assertion,read_private_key
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization
import jwt
from investigation_service.github_intake import Grant

class GitHubSourceTests(unittest.TestCase):
    def setUp(self):
        self.grant=Grant(12,34,"owner/repo","alice")
        self.commit="a"*40;self.tree="b"*40;self.data=b"def total(): return 1\n";self.sha=hashlib.sha1(f"blob {len(self.data)}\0".encode()+self.data).hexdigest()
        self.truncated=False;self.corrupt=False;self.broad_scope=False;self.extra_permission=False;self.revoke_failed=False
        self.requests=[];self.token="installation"
        self.client=httpx.Client(transport=httpx.MockTransport(self.handle))
        self.addCleanup(self.client.close)
        self.source=GitHubSource(self.client,"app",b"test")

    def handle(self,request):
        self.requests.append(request)
        self.assertEqual(request.url.host,"api.github.com")
        path=request.url.path
        if path=="/app/installations/12/access_tokens":
            self.assertEqual(json.loads(request.content),{"repository_ids":[34],"permissions":{"contents":"read"}})
            permissions={"contents":"read","metadata":"read"}
            if self.extra_permission: permissions["issues"]="read"
            return httpx.Response(201,json={"token":self.token,"permissions":permissions})
        self.assertEqual(request.headers["Authorization"],"Bearer "+self.token)
        if path=="/installation/token":
            self.assertEqual(request.method,"DELETE")
            return httpx.Response(403 if self.revoke_failed else 204)
        if path=="/installation/repositories":
            return httpx.Response(200,json={"total_count":2 if self.broad_scope else 1,
                "repositories":[{"id":34,"full_name":"owner/repo"}]})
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
        self.assertEqual(self.requests[-1].url.path,"/installation/token")
        with self.assertRaises(ValueError):self.source.acquire(self.grant,"main")

    @patch("investigation_service.github_source.app_assertion",return_value="app-jwt")
    def test_stateless_installation_token_is_opaque_and_revoked(self,_):
        # Synthetic shape only: no real token, no JWT decoding or claims trust.
        self.token="ghs_42_"+"a"*60+"."+"b"*300+"."+"c"*140
        snapshot=self.source.acquire(self.grant,self.commit)
        self.assertEqual(snapshot.files[0].git_sha,self.sha)
        self.assertEqual(self.requests[-1].url.path,"/installation/token")
        self.assertEqual(self.requests[-1].headers["Authorization"],"Bearer "+self.token)
        self.broad_scope=True
        with self.assertRaisesRegex(GitHubSourcePolicyError,"scope mismatch"):
            self.source.acquire(self.grant,self.commit)
        self.assertEqual(self.requests[-1].url.path,"/installation/token")

    @patch("investigation_service.github_source.app_assertion",return_value="app-jwt")
    def test_malformed_bearer_never_transmitted(self,_):
        for value in ("","bad token","bad\r\nHeader: value","bad\x00","nonascii-é","x"*(MAX_INSTALLATION_TOKEN_BYTES+1),None):
            with self.subTest(kind=type(value).__name__):
                self.token=value;self.requests.clear()
                with self.assertRaises(GitHubSourcePolicyError) as failure:
                    self.source.acquire(self.grant,self.commit)
                self.assertEqual(failure.exception.code,"credential_format")
                self.assertEqual(len(self.requests),1)

    @patch("investigation_service.github_source.app_assertion",return_value="app-jwt")
    def test_truncated_and_corrupt_refused(self,_):
        self.truncated=True
        with self.assertRaisesRegex(ValueError,"Tree"):self.source.acquire(self.grant,self.commit)
        self.assertEqual(self.requests[-1].url.path,"/installation/token")
        self.truncated=False;self.corrupt=True
        with self.assertRaisesRegex(ValueError,"blob content"):self.source.acquire(self.grant,self.commit)
        self.assertEqual(self.requests[-1].url.path,"/installation/token")

    @patch("investigation_service.github_source.app_assertion",return_value="app-jwt")
    def test_scope_permissions_and_revocation_refusal(self,_):
        self.broad_scope=True
        with self.assertRaisesRegex(ValueError,"scope mismatch"):self.source.acquire(self.grant,self.commit)
        self.assertEqual(self.requests[-1].url.path,"/installation/token")
        self.assertFalse(any(r.url.path=="/repos/owner/repo" for r in self.requests))
        self.broad_scope=False;self.extra_permission=True
        with self.assertRaisesRegex(ValueError,"read-only"):self.source.acquire(self.grant,self.commit)
        self.assertEqual(self.requests[-1].url.path,"/installation/token")
        self.extra_permission=False;self.revoke_failed=True
        with self.assertRaisesRegex(ValueError,"revocation failed"):self.source.acquire(self.grant,self.commit)

    def test_private_key_permissions_and_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            key=Path(tmp)/"key.pem"; key.write_bytes(b"synthetic")
            key.chmod(0o644)
            with self.assertRaises(ValueError):read_private_key(key)
            key.chmod(0o600)
            self.assertEqual(read_private_key(key),b"synthetic")
            link=Path(tmp)/"link.pem"; link.symlink_to(key)
            with self.assertRaises(OSError):read_private_key(link)

    def test_app_assertion_actual_rsa_signature(self):
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        pem=key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption())
        token=app_assertion("12345",pem,now=100)
        claims=jwt.decode(token,key.public_key(),algorithms=["RS256"],options={"verify_exp":False,"verify_iat":False})
        self.assertEqual(claims,{"iss":"12345","iat":70,"exp":640})
