import os
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from tracker import digest as d


class OptionalMailTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(temp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(temp.name)
        self.now = datetime(2026, 12, 21, 10, tzinfo=timezone.utc)

    @staticmethod
    def paper(day):
        return dict(id=f"2612.000{day}", title="HF skywave MIMO", abstract="HF communication",
                    authors="A", categories=["eess.SP"], published=f"2026-12-{day}T01:00:00Z",
                    comments="", version=1, updated=f"2026-12-{day}T01:00:00Z",
                    url=f"https://arxiv.org/abs/2612.000{day}")

    def seed_queue(self):
        row = dict(self.paper(20), grade="S", labels=["HF"], resources=[])
        d.save(d.PENDING, [[row]])
        return d.PENDING.read_bytes()

    def test_incomplete_configuration_preserves_queue(self):
        original = self.seed_queue()
        cases = [
            {},
            {"SMTP_USER": " ", "EMAIL_SENDER": "  ", "EMAIL_TO": " ", "SMTP_PASS": " "},
            {"SMTP_USER": "user@example.org"},
            {"EMAIL_SENDER": "sender@example.org", "EMAIL_TO": "to@example.org"},
            {"SMTP_USER": "user@example.org", "SMTP_PASS": "unit-test"},
            {"SMTP_USER": "user@example.org", "EMAIL_TO": "to@example.org", "SMTP_PASS": " "},
            {"SMTP_USER": " ", "EMAIL_TO": "to@example.org", "SMTP_PASS": "unit-test"},
        ]
        for config in cases:
            with self.subTest(config=config), patch.dict(os.environ, {"MAIL_ENABLED": "true", **config}, clear=True):
                with patch("smtplib.SMTP_SSL") as smtp:
                    d.deliver()
                smtp.assert_not_called()
                self.assertEqual(d.PENDING.read_bytes(), original)

    def test_sender_can_supply_login(self):
        self.seed_queue()
        config = {"MAIL_ENABLED": "true", "EMAIL_SENDER": "sender@example.org",
                  "EMAIL_TO": "to@example.org", "SMTP_PASS": "unit-test"}
        with patch.dict(os.environ, config, clear=True), patch("smtplib.SMTP_SSL") as smtp:
            client = smtp.return_value.__enter__.return_value
            client.send_message.return_value = {}
            d.deliver()
            smtp.assert_called_once()
            client.login.assert_called_once_with("sender@example.org", "unit-test")
            client.send_message.assert_called_once()
            self.assertEqual(client.send_message.call_args.args[0]["From"], "sender@example.org")
        self.assertEqual(d.load(d.PENDING, []), [])

    def test_complete_configuration_sends_once(self):
        self.seed_queue()
        config = {"MAIL_ENABLED": "true", "SMTP_USER": "user@example.org",
                  "EMAIL_TO": "to@example.org", "SMTP_PASS": "unit-test"}
        with patch.dict(os.environ, config, clear=True), patch("smtplib.SMTP_SSL") as smtp:
            client = smtp.return_value.__enter__.return_value
            client.send_message.return_value = {}
            d.deliver()
            d.deliver()
            smtp.assert_called_once()
            client.login.assert_called_once_with("user@example.org", "unit-test")
            client.send_message.assert_called_once()
        self.assertEqual(d.load(d.PENDING, []), [])

    def test_disabled_archive_preserves_existing_queue(self):
        with patch.dict(os.environ, {"MAIL_ENABLED": "false"}, clear=True):
            with patch.object(d, "harvest", return_value=[self.paper(19)]):
                d.archive(self.now, "2026-12-19")
            original = self.seed_queue()
            with patch.object(d, "harvest", return_value=[self.paper(20)]):
                d.archive(self.now, "2026-12-21", daily=True)
        self.assertEqual(d.PENDING.read_bytes(), original)
        self.assertEqual(d.load(d.INDEX, {})["papers"], 2)
