"""Bounded read-only GitHub App acquisition by immutable Git object identity.

No clone, checkout, package install, or repository code execution. Credentials
are held only by the operator acquisition process and never sent to a worker.
"""
import base64
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import json
import re
import os
from pathlib import Path
import stat
import time
import httpx
import jwt
from investigator.snapshot import _canonical
from .github_intake import Grant,SHA

MAX_TREE_RESPONSE=4*1024*1024
MAX_FILES=80
MAX_FILE_BYTES=96*1024
MAX_SOURCE_BYTES=768*1024
MAX_TREE_ENTRIES=10000
SUPPORTED=(".py",".ts",".mts",".cts",".tsx")

@dataclass(frozen=True)
class SourceFile:
    path:str
    git_sha:str
    source:str

@dataclass(frozen=True)
class SourceSnapshot:
    repository:str
    commit:str
    tree:str
    files:tuple[SourceFile,...]
    skipped:int

def app_assertion(app_id:str,private_key:bytes,now=None):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}",app_id):raise ValueError("Invalid GitHub App ID")
    now=int(time.time()) if now is None else now
    return jwt.encode({"iss":app_id,"iat":now-30,"exp":now+540},private_key,algorithm="RS256")

def read_private_key(path:Path):
    """Only a private operator-owned regular file, never a request parameter."""
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as stream:
        info=os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or stat.S_IMODE(info.st_mode)&0o077:
            raise ValueError("GitHub App key file must be private and owner-controlled")
        key=stream.read(65537)
    if not key or len(key)>65536:raise ValueError("Invalid GitHub App key file size")
    return key

class GitHubApiError(ValueError):
    """An HTTP failure with a non-sensitive numeric status only."""
    def __init__(self,status,message="GitHub request failed"):
        self.status=status
        super().__init__(message)


class GitHubSource:
    def __init__(self,client:httpx.Client, app_id:str,private_key:bytes):
        self.client=client;self.app_id=app_id;self.private_key=private_key

    def _request(self,method,path,token,limit=MAX_TREE_RESPONSE,body=None):
        # Never follow redirects, use response URLs, or inherit arbitrary proxy auth.
        if not path.startswith("/") or path.startswith("//"):raise ValueError("Invalid GitHub API path")
        headers={"Authorization":"Bearer "+token,"Accept":"application/vnd.github+json","X-GitHub-Api-Version":"2022-11-28"}
        with self.client.stream(method,"https://api.github.com"+path,headers=headers,json=body,follow_redirects=False) as response:
            if not 200<=response.status_code<300:raise GitHubApiError(response.status_code)
            data=bytearray()
            for chunk in response.iter_bytes(chunk_size=65536):
                if len(data)+len(chunk)>limit:raise ValueError("GitHub response exceeds budget")
                data.extend(chunk)
        result=json.loads(data)
        if not isinstance(result,dict):raise ValueError("Invalid GitHub response")
        return result

    def _revoke_token(self,token):
        response=self.client.delete("https://api.github.com/installation/token",
                                    headers={"Authorization":"Bearer "+token,
                                             "Accept":"application/vnd.github+json",
                                             "X-GitHub-Api-Version":"2022-11-28"},
                                    follow_redirects=False)
        if response.status_code!=204:raise GitHubApiError(response.status_code,"Installation credential revocation failed")

    @contextmanager
    def _token(self,grant):
        result=self._request("POST",f"/app/installations/{grant.installation_id}/access_tokens",
                            app_assertion(self.app_id,self.private_key),limit=65536,
                            body={"repository_ids":[grant.repository_id],"permissions":{"contents":"read"}})
        token=result.get("token")
        if not isinstance(token,str) or not token or len(token)>2048 or not re.fullmatch(r"[A-Za-z0-9_-]+",token):
            raise ValueError("Invalid installation credential")
        try:
            permissions=result.get("permissions")
            if (not isinstance(permissions,dict) or permissions.get("contents")!="read"
                    or any(key not in ("contents","metadata") or value!="read" for key,value in permissions.items())):
                raise ValueError("Installation token not narrowly read-only")
            scope=self._request("GET","/installation/repositories?per_page=2",token,limit=256*1024)
            repos=scope.get("repositories")
            if (scope.get("total_count")!=1 or not isinstance(repos,list) or len(repos)!=1
                    or repos[0].get("id")!=grant.repository_id
                    or repos[0].get("full_name","").lower()!=grant.repository.lower()):
                raise ValueError("Installation credential repository scope mismatch")
            yield token
        finally:
            self._revoke_token(token)

    def acquire(self,grant:Grant,commit:str)->SourceSnapshot:
        if not SHA.fullmatch(commit):raise ValueError("Full immutable Git commit SHA required")
        with self._token(grant) as token:
            return self._acquire(grant,commit,token)

    def _acquire(self,grant,commit,token):
        prefix="/repos/"+grant.repository
        repo=self._request("GET",prefix,token,limit=128*1024)
        if repo.get("id")!=grant.repository_id or repo.get("full_name","").lower()!=grant.repository.lower():
            raise ValueError("GitHub repository identity mismatch")
        resolved=self._request("GET",prefix+"/git/commits/"+commit,token)
        tree=resolved.get("tree",{}).get("sha")
        if resolved.get("sha")!=commit or not isinstance(tree,str) or not SHA.fullmatch(tree):
            raise ValueError("GitHub commit identity mismatch")
        response=self._request("GET",prefix+"/git/trees/"+tree+"?recursive=1",token)
        entries=response.get("tree")
        if response.get("sha")!=tree or response.get("truncated") is not False or not isinstance(entries,list) or len(entries)>MAX_TREE_ENTRIES:
            raise ValueError("Tree is truncated, oversized or mismatched")
        selected=[]; skipped=0; total=0; seen=set()
        for entry in sorted(entries,key=lambda e:e["path"]):
            path=entry["path"]; key=_canonical(path)
            if key in seen:raise ValueError("Colliding Git tree path")
            seen.add(key)
            if entry.get("type")!="blob" or entry.get("mode") not in ("100644","100755") or not path.endswith(SUPPORTED):
                continue
            if any(p in {"node_modules","vendor","dist","build",".next",".git","__pycache__",".venv"} for p in path.split("/")):
                skipped+=1;continue
            size,sha=entry.get("size"),entry.get("sha")
            if type(size) is not int or size<0 or not isinstance(sha,str) or not SHA.fullmatch(sha):raise ValueError("Invalid blob descriptor")
            if size>MAX_FILE_BYTES or len(selected)>=MAX_FILES or total+size>MAX_SOURCE_BYTES:
                skipped+=1;continue
            selected.append((path,sha,size));total+=size
        files=[]
        deadline=time.monotonic()+90
        for path,sha,size in selected:
            if time.monotonic()>deadline:raise ValueError("Source acquisition exceeded deadline")
            blob=self._request("GET",prefix+"/git/blobs/"+sha,token,limit=256*1024)
            if blob.get("sha")!=sha or blob.get("size")!=size or blob.get("encoding")!="base64":raise ValueError("Blob identity mismatch")
            data=base64.b64decode(blob["content"].replace("\n",""),validate=True)
            if len(data)!=size or hashlib.sha1(f"blob {size}\0".encode()+data).hexdigest()!=sha:
                raise ValueError("Git blob content mismatch")
            try: source=data.decode("utf-8")
            except UnicodeError:
                skipped+=1;continue
            files.append(SourceFile(path,sha,source))
        return SourceSnapshot(grant.repository,commit,tree,tuple(files),skipped)
