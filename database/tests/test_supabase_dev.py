import hashlib
import io
import os
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from psycopg.conninfo import conninfo_to_dict
from database import supabase_dev as dev


class TargetTests(unittest.TestCase):
    uri = "postgresql://postgres.example:fake%23pass%40word@pool.invalid:5432/postgres"

    def setUp(self):
        target = hashlib.sha256(b"postgres.example@pool.invalid").hexdigest()
        override = patch.object(dev,"TARGET",target)
        override.start()
        self.addCleanup(override.stop)

    def test_pins_tls_and_decodes_once(self):
        for suffix in ("","?sslmode=verify-full"):
            cfg=conninfo_to_dict(dev.target_dsn(self.uri+suffix))
            self.assertEqual(cfg["password"],"fake#pass@word")
            self.assertEqual(cfg["sslmode"],"verify-full")
            self.assertEqual(cfg["host"],"pool.invalid")

    def test_changed_root_is_rejected(self):
        with patch("pathlib.Path.read_bytes",return_value=b"other root"):
            with self.assertRaises(dev.Refused):
                dev.target_dsn(self.uri)

    def test_refuse_bad_target_or_options(self):
        for uri in ("",self.uri.replace("example","other"),self.uri.replace("5432","6543"),
                    self.uri.replace("pool.invalid","other.invalid"),self.uri+"?sslmode=disable",
                    self.uri+"?hostaddr=127.0.0.1",self.uri.replace("%23","#"),
                    self.uri.replace("%40","@"),self.uri.replace("%23","%zz")):
            with self.assertRaises(dev.Refused):
                dev.target_dsn(uri)

    def test_error_does_not_expose_uri(self):
        with patch.dict(os.environ,PROJECTX_DATABASE_ADMIN_URL=self.uri), \
                patch.object(dev,"connect_database",side_effect=ValueError(self.uri)), \
                redirect_stdout(io.StringIO()) as stream:
            self.assertEqual(dev.main(),1)
        self.assertNotIn("fake",stream.getvalue())
        self.assertNotIn("pool.invalid",stream.getvalue())

    @unittest.skipUnless(os.getenv("PROJECTX_TEST_DATABASE_URL"), "requires disposable PostgreSQL")
    def test_plain_local_connection_refused(self):
        with self.assertRaisesRegex(dev.Refused, "tls_required"):
            dev.preflight(os.environ["PROJECTX_TEST_DATABASE_URL"])

    def test_failed_preflight_never_opens_write_connection(self):
        with patch.object(dev, "preflight", side_effect=dev.Refused("blocked")), \
                patch.object(dev, "connect_database") as connect:
            with self.assertRaises(dev.Refused):
                dev.provision("unused")
            connect.assert_not_called()
