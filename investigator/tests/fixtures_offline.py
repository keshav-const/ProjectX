"""Original synthetic npm package and lock, no network or third-party source."""
import base64
import gzip
import hashlib
import io
import json
from pathlib import Path
import tarfile


def offline_fixture(cache: Path) -> dict[str, bytes]:
    cache.mkdir()
    package = {"name": "projectx-fixture-math", "version": "1.0.0", "type": "module", "main": "index.js"}
    payload = io.BytesIO()
    with tarfile.open(fileobj=payload, mode="w") as archive:
        for name, data in (("package/package.json", json.dumps(package).encode()),
                           ("package/index.js", b"export const uniqueTotal = (items) => [...new Set(items)].reduce((a,b)=>a+b,0);")):
            member = tarfile.TarInfo(name)
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))
    compressed = gzip.compress(payload.getvalue(), mtime=0)
    digest = hashlib.sha512(compressed).digest()
    (cache / (digest.hex() + ".tgz")).write_bytes(compressed)
    root = {"name": "synthetic-projectx", "type": "module", "dependencies": {"projectx-fixture-math": "1.0.0"}}
    lock = {"lockfileVersion": 3, "packages": {"": root, "node_modules/projectx-fixture-math":
            {"version": "1.0.0", "resolved": "https://registry.npmjs.org/projectx-fixture-math/-/projectx-fixture-math-1.0.0.tgz",
             "integrity": "sha512-" + base64.b64encode(digest).decode()}}}
    return {"package.json": json.dumps(root).encode(), "package-lock.json": json.dumps(lock).encode()}
