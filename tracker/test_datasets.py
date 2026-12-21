from datetime import datetime, timezone
from unittest import TestCase
from unittest.mock import patch

from .datasets import refresh, normalize, verify
from .digest import dataset_updates


class CatalogTests(TestCase):
    def entry(self, n=1, kind="IsVersionOf"):
        return dict(doi=f"10.5281/zenodo.{n}", titles=[{"title": "SuperDARN polar cap observations"}],
                    relatedIdentifiers=[dict(relationType=kind, relatedIdentifierType="DOI",
                                             relatedIdentifier="10.5281/zenodo.0")],
                    updated=f"2026-12-1{n}", registered=f"2026-12-1{n}",
                    dates=[dict(dateType="Issued", date=f"2026-12-1{n}")])

    def test_distinct_versions(self):
        self.assertIsNone(normalize(self.entry(0, "HasVersion")))
        before = refresh({}, [self.entry()], "2026-12-12", lambda r, t: None)
        self.assertEqual(before["items"][0]["event"], "历史收录")
        after = refresh(before, [self.entry(2), self.entry()], "2026-12-13", lambda r, t: None)
        self.assertEqual(len(after["items"]), 1)
        self.assertEqual(after["items"][0]["event"], "版本更新")
        self.assertTrue(after["items"][0]["doi"].endswith(".2"))

    def test_open_requires_files(self):
        row = normalize(self.entry())
        with patch("tracker.datasets.get", return_value=dict(doi=row["doi"], metadata={"access_right":"open"})):
            verify(row, "2026-12-12")
        self.assertEqual(row["access"], "unknown")

    def test_access_and_metadata_changes(self):
        before = refresh({}, [self.entry()], "2026-12-12", lambda r, t: r.update(access="embargoed"))
        after = refresh(before, [], "2026-12-13", lambda r, t: r.update(access="open"))
        self.assertEqual(after["items"][0]["event"], "转为开放")
        row = self.entry()
        row["updated"] = "2026-12-14"
        newer = refresh(after, [row], "2026-12-14", lambda r, t: None)
        self.assertEqual(newer["items"][0]["observed"], "2026-12-13")

    def test_sciencedb_release(self):
        from .datasets import science_access, changes
        doi = "10.57760/sciencedb.example"
        html = '<script type="application/ld+json">{"identifier":"https://doi.org/10.57760/sciencedb.example","conditionsOfAccess":"EMBARGO"}</script>'
        before = dict(doi=doi, access=science_access(doi, html), version="1")
        after = dict(before, access=science_access(doi, html.replace("EMBARGO", "PUBLIC")))
        self.assertEqual(changes(before, after, False), "转为开放")
        with self.assertRaises(ValueError):
            science_access(doi + "2", html)

    def test_mail_only_once(self):
        row = dict(doi="10.5281/zenodo.1", access="open", issued="2026-12-12", observed="2026-12-13", event="首次收录")
        now = datetime(2026, 12, 14, tzinfo=timezone.utc)
        with patch("tracker.digest.load", return_value={"items": [row]}):
            key = dataset_updates({}, now)[0][0]
            self.assertFalse(dataset_updates({"reported_datasets": [key]}, now))
            for event in ["历史收录", "首次收录"]:
                row.update(issued="2010-01-01", event=event)
                self.assertFalse(dataset_updates({}, now))
