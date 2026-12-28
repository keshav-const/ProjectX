"""Private, content-addressed evidence. Integrity, not signed attestation."""
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

MAX_ARTIFACT=2*1024*1024
SHA=re.compile(r"[a-f0-9]{64}")

class Artifacts:
    def __init__(self, root: Path):
        self.root=root/"artifacts"
        self.root.mkdir(mode=0o700,exist_ok=True)
    def put(self, report: dict) -> str:
        data=json.dumps(report,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
        if len(data)>MAX_ARTIFACT: raise ValueError("Artifact exceeds budget")
        digest=hashlib.sha256(data).hexdigest()
        target=self.root/(digest+".json")
        fd, name=tempfile.mkstemp(dir=self.root,prefix=".artifact-")
        temp=Path(name)
        try:
            with os.fdopen(fd,"wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            try: os.link(temp,target)
            except FileExistsError:
                if self.read(digest)!=data: raise ValueError("Existing artifact mismatch")
            dir_fd=os.open(self.root,os.O_DIRECTORY)
            try: os.fsync(dir_fd)
            finally: os.close(dir_fd)
        finally: temp.unlink(missing_ok=True)
        return digest

    def read(self, digest: str) -> bytes:
        if not SHA.fullmatch(digest): raise ValueError("Invalid artifact digest")
        fd=os.open(self.root/(digest+".json"),os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd,"rb") as stream: data=stream.read(MAX_ARTIFACT+1)
        if len(data)>MAX_ARTIFACT or hashlib.sha256(data).hexdigest()!=digest:
            raise ValueError("Artifact integrity mismatch")
        return data
