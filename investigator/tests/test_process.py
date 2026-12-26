import os
from pathlib import Path
import sys
import tempfile
import time
import unittest

from investigator.process import run_bounded


class ProcessTests(unittest.TestCase):
    def run_python(self, source, **kwargs):
        with tempfile.TemporaryDirectory() as path:
            return run_bounded([sys.executable, "-I", "-c", source], cwd=Path(path),
                               env={"PATH": os.defpath}, timeout=kwargs.pop("timeout", 2), **kwargs)

    def test_drains_both_streams(self):
        result = self.run_python("import sys; print('out'); print('err', file=sys.stderr)")
        self.assertEqual(result.reason, "completed")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "out\n")
        self.assertEqual(result.stderr, "err\n")

    def test_flood_is_terminated_and_excerpt_bounded(self):
        result = self.run_python("import os;\nwhile True: os.write(1, b'x' * 8192)",
                                 output_limit=32768, tail_limit=1024)
        self.assertEqual(result.reason, "output_limit")
        self.assertEqual(result.output_bytes, 32769)
        self.assertLessEqual(len(result.stdout), 1024)

    def test_timeout_and_cancellation(self):
        self.assertEqual(self.run_python("import time; time.sleep(60)", timeout=0.15).reason, "timeout")
        started = time.monotonic()
        self.assertEqual(self.run_python("import time; time.sleep(60)",
                                         cancelled=lambda: time.monotonic() - started > 0.15).reason, "cancelled")

    def test_cancelled_before_launch(self):
        result = self.run_python("raise RuntimeError('should never run')", cancelled=lambda: True)
        self.assertEqual(result.reason, "cancelled")
        self.assertEqual(result.output_bytes, 0)

    def test_child_holding_pipe_does_not_keep_run_alive(self):
        result = self.run_python("import subprocess,sys; subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); print('done')")
        self.assertEqual(result.reason, "completed")
        self.assertEqual(result.stdout.strip(), "done")


if __name__ == "__main__":
    unittest.main()
