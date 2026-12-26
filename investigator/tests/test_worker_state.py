from pathlib import Path
import tempfile
import unittest
from investigator.worker_state import PendingContainer, WorkerJournal, WorkerStateError


class WorkerStateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "worker"
        self.record = PendingContainer("projectx-investigation-" + "a"*32, "sha256:"+"b"*64, "python-unittest", "daemon")

    def test_private_durable_record_and_new_controller(self):
        with WorkerJournal(self.path).locked() as journal:
            journal.begin(self.record)
            journal.mark_created("c"*64)
        with WorkerJournal(self.path).locked() as journal:
            record = journal.pending()
            self.assertEqual(record.container_id, "c"*64)
            self.assertEqual(record.daemon_id, "daemon")
            with self.assertRaises(WorkerStateError):
                journal.begin(self.record)
            journal.clear()
        with WorkerJournal(self.path).locked() as journal:
            self.assertIsNone(journal.pending())

    def test_concurrent_controller_rejected(self):
        with WorkerJournal(self.path).locked():
            with self.assertRaisesRegex(WorkerStateError, "leased"):
                with WorkerJournal(self.path).locked():
                    self.fail("second controller acquired same worker")

    def test_malformed_pending_record_fails_closed(self):
        with WorkerJournal(self.path).locked():
            path = self.path / "pending.json"
            path.write_text('{"name":"unrelated"}')
            path.chmod(0o600)
        with WorkerJournal(self.path).locked() as journal:
            with self.assertRaises(WorkerStateError):
                journal.pending()

    def test_insecure_directory_rejected(self):
        self.path.mkdir(mode=0o755)
        with self.assertRaises(WorkerStateError):
            with WorkerJournal(self.path).locked():
                self.fail("insecure worker state accepted")
