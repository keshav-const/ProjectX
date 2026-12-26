import base64
import gzip
import hashlib
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest

from investigator.offline import prepare_dependencies
from investigator.snapshot import Snapshot, validate_archive


def tar_bytes(files):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w") as archive:
        for name, contents in files.items():
            member = tarfile.TarInfo(name)
            member.size = len(contents)
            archive.addfile(member, io.BytesIO(contents))
    return out.getvalue()


class OfflineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.cache = self.root / "cache"
        self.cache.mkdir()
        self.index = 0
        self.package = {"name": "fixture-math", "version": "1.0.0", "type": "module", "main": "index.js"}
        self.root_package = {"name": "synthetic", "dependencies": {"fixture-math": "1.0.0"}}

    def fixture(self, *, package=None, extra=None, entry_update=None, root=None):
        package = package if package is not None else self.package
        files = {"package/package.json": json.dumps(package).encode(), "package/index.js": b"export const add=(a,b)=>a+b;"}
        files.update(extra or {})
        blob = gzip.compress(tar_bytes(files), mtime=0)
        digest = hashlib.sha512(blob).digest()
        (self.cache / (digest.hex() + ".tgz")).write_bytes(blob)
        entry = {"version": "1.0.0", "resolved": "https://registry.npmjs.org/fixture-math/-/fixture-math-1.0.0.tgz",
                 "integrity": "sha512-" + base64.b64encode(digest).decode()}
        entry.update(entry_update or {})
        root = root if root is not None else self.root_package
        lock = {"lockfileVersion": 3, "packages": {"": root, "node_modules/fixture-math": entry}}
        self.index += 1
        path = self.root / f"source-{self.index}.tar"
        path.write_bytes(tar_bytes({"package.json": json.dumps(root).encode(), "package-lock.json": json.dumps(lock).encode(), "billing.mts": b"export const x=1;"}))
        return Snapshot(path, validate_archive(path)), digest.hex()

    def output(self):
        self.index += 1
        return self.root / f"deps-{self.index}.tar"

    def test_verified_bundle_is_deterministic(self):
        snapshot, digest = self.fixture()
        first = prepare_dependencies(snapshot, self.cache, self.output())
        second = prepare_dependencies(snapshot, self.cache, self.output())
        self.assertEqual(first.manifest, second.manifest)
        self.assertEqual(first.manifest["packages"][0]["sha512"], digest)
        self.assertEqual(first.path.read_bytes(), second.path.read_bytes())
        with tarfile.open(first.path) as archive:
            self.assertEqual(set(archive.getnames()), {"node_modules/fixture-math/package.json", "node_modules/fixture-math/index.js"})

    def test_missing_or_modified_cache_fails_closed(self):
        snapshot, digest = self.fixture()
        with self.assertRaisesRegex(ValueError, "cache"):
            prepare_dependencies(snapshot, None, self.output())
        path = self.cache / (digest + ".tgz")
        path.write_bytes(b"substituted")
        with self.assertRaisesRegex(ValueError, "integrity"):
            prepare_dependencies(snapshot, self.cache, self.output())

    def test_rejects_lifecycle_native_traversal_non_registry_and_nested(self):
        for changes in (
            {"package": {**self.package, "scripts": {"install": "ignored"}}},
            {"extra": {"package/addon.node": b"a"}},
            {"extra": {"package/../outside": b"x"}},
            {"extra": {"package/node_modules/x/file.js": b"x"}},
            {"entry_update": {"resolved": "file:../not-allowed"}},
            {"entry_update": {"hasInstallScript": True}},
            {"entry_update": {"integrity": "sha256-abc"}},
        ):
            with self.subTest(changes=changes):
                snapshot, _ = self.fixture(**changes)
                with self.assertRaises(ValueError):
                    prepare_dependencies(snapshot, self.cache, self.output())

    def test_dependency_free_project_requires_no_cache(self):
        path = self.root / "empty-source.tar"
        path.write_bytes(tar_bytes({"billing.mts": b"export const x=1;"}))
        self.assertIsNone(prepare_dependencies(Snapshot(path, validate_archive(path)), None, self.output()))

    def test_vendored_node_modules_rejected(self):
        path = self.root / "vendored.tar"
        path.write_bytes(tar_bytes({"node_modules/fixture/index.js": b"x"}))
        with self.assertRaisesRegex(ValueError, "Vendored"):
            prepare_dependencies(Snapshot(path, validate_archive(path)), self.cache, self.output())
