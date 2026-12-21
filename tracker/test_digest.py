import os
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from tracker import digest as d


class ArchiveTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(temp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(temp.name)
        self.now = datetime(2026, 12, 21, 10, tzinfo=timezone.utc)
        self.env = patch.dict(os.environ, {"SMTP_USER": "user@example.org", "EMAIL_TO": "me@example.org",
                                          "SMTP_PASS": "unit-test", "OPENAI_COMPAT_API_KEY": ""})
        self.env.start()
        self.addCleanup(self.env.stop)

    def row(self, day):
        return dict(id=f"2612.000{day}", title="HF skywave MIMO", abstract="HF communication",
                    authors="A", categories=["eess.SP"], published=f"2026-12-{day}T01:00:00Z", comments="", version=1,
                    updated=f"2026-12-{day}T01:00:00Z", url="https://arxiv.org/abs/2612.00001")

    def run_archive(self, day, daily):
        with patch.object(d, "harvest", return_value=[self.row(day)]):
            d.archive(self.now, f"2026-12-{day}", daily=daily)

    def test_initial_and_daily(self):
        self.run_archive(19, False)
        self.assertFalse(d.PENDING.exists())
        self.run_archive(20, True)
        self.run_archive(20, True)
        self.assertEqual(len(d.load(d.PENDING, [])), 1)
        self.assertEqual(d.load(d.INDEX, {})["papers"], 2)
        self.assertEqual(len(d.load(Path("data/feeds/last_7_days.json"), [])), 2)
        self.assertEqual(len(d.load(Path("docs/catalog.json"), [])), 2)

    def test_delivery_retry(self):
        self.run_archive(19, False)
        self.run_archive(20, True)
        with patch("smtplib.SMTP_SSL", side_effect=OSError), self.assertRaises(OSError):
            d.deliver()
        self.run_archive(21, True)
        self.assertEqual(len(d.load(d.PENDING, [])), 2)
        with patch("smtplib.SMTP_SSL") as server:
            send = server.return_value.__enter__.return_value.send_message
            send.return_value = {}
            d.deliver()
            self.assertEqual(len(d.load(d.PENDING, [])), 1)
            d.deliver()
            d.deliver()
            self.assertEqual(send.call_count, 2)
        self.assertEqual(d.load(d.PENDING, []), [])

    def test_no_advance_on_api_failure(self):
        self.run_archive(19, False)
        with patch.object(d, "harvest", side_effect=OSError), self.assertRaises(OSError):
            d.archive(self.now, "2026-12-21", daily=True)
        self.assertEqual(d.load(d.INDEX, {})["through"], "2026-12-19")

    def test_empty_weekend_requeries_before_commit(self):
        self.run_archive(19, False)
        with patch.object(d, "harvest", side_effect=[[], [self.row(20)]]) as call:
            d.archive(self.now, "2026-12-21", daily=True)
            self.assertLess(call.call_args_list[1].args[0], call.call_args_list[0].args[0])
        self.assertEqual(d.load(d.INDEX, {})["papers"], 2)
        with patch.object(d, "harvest", return_value=[]), self.assertRaises(RuntimeError):
            d.archive(self.now, "2026-12-22", daily=True)
        self.assertEqual(d.load(d.INDEX, {})["through"], "2026-12-21")

    def test_llm_failure_preserves_abstract(self):
        row = dict(self.row(20), labels=["HF"])
        with patch.dict(os.environ, {"OPENAI_COMPAT_API_KEY": "unit-test"}), patch.object(d, "urlopen", side_effect=OSError):
            d.annotate(row)
        self.assertNotIn("note", row)
        self.assertTrue(row["abstract"])
