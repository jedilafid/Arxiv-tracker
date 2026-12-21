import unittest
from datetime import datetime, timezone

from tracker.pipeline import classify, merge, select_mail, window


class ClassificationTests(unittest.TestCase):
    def test_hf_skywave_mimo(self):
        topics, grade = classify(
            "HF skywave MIMO channel modeling",
            "We study high-frequency ionospheric skywave propagation and MIMO channel estimation.",
        )
        self.assertTrue({"hf_propagation", "mimo_channel"}.issubset(topics))
        self.assertIn(grade, ("S", "A", "B"))

    def test_polar_ionosphere_prediction(self):
        topics, grade = classify(
            "Polar ionosphere prediction using neural networks",
            "We forecast total electron content in the Arctic ionosphere.",
        )
        self.assertTrue({"polar_ionosphere", "ionosphere_prediction"}.issubset(topics))
        self.assertIn(grade, ("S", "A", "B"))

    def test_other_disciplines(self):
        for title in ["Teukolsky waveform", "Auroral lines in starburst galaxies", "Auroral ultracool dwarf"]:
            self.assertEqual(classify(title, "", ["astro-ph.GA"]), ([], "B"))

    def test_general_time_series(self):
        topics, grade = classify(
            "Multivariate time series forecasting",
            "A transformer predicts future values in general time series datasets.",
        )
        self.assertIn("forecasting", topics)
        self.assertIn(grade, ("S", "A", "B"))

    def test_scientific_machine_learning(self):
        topics, grade = classify(
            "Physics-informed neural networks for partial differential equations",
            "We study scientific machine learning for solving PDEs.",
        )
        self.assertIn("scientific_ml", topics)
        self.assertIn(grade, ("S", "A", "B"))

    def test_unrelated_human_action(self):
        topics, grade = classify(
            "Human action recognition from video",
            "We classify human activities from RGB video frames.",
        )
        self.assertEqual(grade, "B")
        self.assertFalse(set(topics) & {"hf_propagation", "mimo_channel", "polar_ionosphere", "ionosphere_prediction"})


class FeedTests(unittest.TestCase):
    def test_oai_versions(self):
        from tracker.harvest import parse_page
        feed = b"""<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/"><ListRecords>
        <record><header><datestamp>2026-12-20</datestamp></header><metadata>
        <arXivRaw xmlns="http://arxiv.org/OAI/arXivRaw/"><id>2612.01234</id>
        <version version="v1"><date>Fri, 18 Dec 2026 11:00:00 GMT</date></version>
        <version version="v2"><date>Sun, 20 Dec 2026 11:00:00 GMT</date></version>
        <title>HF skywave</title></arXivRaw></metadata></record>
        <resumptionToken>next%3D1</resumptionToken></ListRecords></OAI-PMH>"""
        rows, token = parse_page(feed)
        self.assertEqual(token, "next%3D1")
        self.assertEqual((rows[0]["id"], rows[0]["version"]), ("2612.01234", 2))
        self.assertTrue(rows[0]["published"].startswith("2026-12-18"))

    def test_merge_keeps_latest_version(self):
        existing = [{"id": "2612.00001", "version": 3, "title": "Current"}]
        incoming = [
            {"id": "2612.00001", "version": 2, "title": "Older"},
            {"id": "2612.00002", "version": 1, "title": "New"},
        ]
        merged = {record["id"]: record for record in merge(existing, incoming)}
        self.assertEqual(len(merged), 2)
        self.assertEqual(merged["2612.00001"]["version"], 3)
        self.assertEqual(merged["2612.00001"]["title"], "Current")
        self.assertEqual(merged["2612.00002"]["version"], 1)

    def test_merge_accepts_newer_incoming_version(self):
        merged = merge(
            [{"id": "2612.00001", "version": 1}],
            [{"id": "2612.00001", "version": 2}],
        )
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]["version"], 2)

    def test_window_uses_published_time(self):
        records = [
            {"id": "recent", "published": "2026-12-20T12:00:00Z"},
            {"id": "old", "published": "2026-12-10T12:00:00Z"},
            {"id": "future", "published": "2026-12-22T12:00:00Z"},
        ]
        now = datetime(2026, 12, 21, 12, tzinfo=timezone.utc)
        self.assertEqual([r["id"] for r in window(records, now, 3)], ["recent"])


class MailSelectionTests(unittest.TestCase):
    @staticmethod
    def record(index, grade, topics):
        return {"id": f"2612.{index:05d}", "version": 1, "grade": grade,
                "topics": topics, "title": f"Paper {index}"}

    def test_selection_limits_and_priority(self):
        records = [self.record(i, "A", ["hf_propagation"]) for i in range(1, 13)]
        records += [self.record(i, "S", ["mimo_channel"]) for i in range(13, 16)]
        records += [self.record(16, "B", ["hf_propagation"])]
        selected = select_mail(records)
        self.assertLessEqual(len(selected), 10)
        self.assertTrue(all(r["grade"] != "B" for r in selected))
        self.assertEqual([r["grade"] for r in selected[:3]], ["S", "S", "S"])

    def test_general_forecasting_cap(self):
        records = [self.record(i, "A", ["forecasting"]) for i in range(1, 6)]
        records += [self.record(6, "A", ["hf_propagation"])]
        selected = select_mail(records)
        self.assertLessEqual(sum(r["topics"] == ["forecasting"] for r in selected), 2)
        self.assertTrue(any(r["id"] == "2612.00006" for r in selected))


if __name__ == "__main__":
    unittest.main()
