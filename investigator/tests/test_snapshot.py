import hashlib
import io
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from investigator.snapshot import validate_archive


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "input.tar"

    def archive(self, entries):
        with tarfile.open(self.path, "w") as archive:
            for name, kind, content in entries:
                member = tarfile.TarInfo(name)
                member.type = kind
                if kind == tarfile.REGTYPE:
                    member.size = len(content)
                    archive.addfile(member, io.BytesIO(content))
                else:
                    member.linkname = content.decode()
                    archive.addfile(member)

    def test_records_exact_archive_and_root_dependency_hashes(self):
        self.archive([("src/app.ts", tarfile.REGTYPE, b"hi"), ("package-lock.json", tarfile.REGTYPE, b"{}")])
        manifest = validate_archive(self.path)
        self.assertEqual(manifest["archive_sha256"], hashlib.sha256(self.path.read_bytes()).hexdigest())
        self.assertEqual(manifest["file_count"], 2)
        self.assertEqual(manifest["file_bytes"], 4)
        self.assertEqual(manifest["dependency_files"], [{"path": "package-lock.json", "sha256": hashlib.sha256(b"{}").hexdigest()}])

    def test_unsafe_paths_and_collision(self):
        for names in (("../escape",), ("/absolute",), ("a", "a"), ("A/x", "a/y"), ("a/b", "a"), ("a", "a/b"), ("a\\b",)):
            with self.subTest(names=names):
                self.archive([(name, tarfile.REGTYPE, b"x") for name in names])
                with self.assertRaises(ValueError):
                    validate_archive(self.path)

    def test_links_and_special_files_rejected(self):
        for kind in (tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.FIFOTYPE):
            self.archive([("escape", kind, b"../outside")])
            with self.assertRaisesRegex(ValueError, "unsupported"):
                validate_archive(self.path)

    def test_member_and_archive_limits(self):
        self.archive([("a", tarfile.REGTYPE, b"x"), ("b", tarfile.REGTYPE, b"y")])
        with patch("investigator.snapshot.MAX_MEMBERS", 1):
            with self.assertRaisesRegex(ValueError, "too many"):
                validate_archive(self.path)
        with patch("investigator.snapshot.MAX_SNAPSHOT_BYTES", 512):
            with self.assertRaisesRegex(ValueError, "archive limit"):
                validate_archive(self.path)
