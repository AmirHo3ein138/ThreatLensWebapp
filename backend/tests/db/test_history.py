"""History repository tests use temporary SQLite files and synthetic data only."""

import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from threatlens.db.history import History

REPORT = {"assessment": {"verdict": "NO_KNOWN_THREAT", "score": 0}, "results": []}


class HistoryTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "history.sqlite3"
        self.history = History(self.path)

    def add_completed(self, ioc, report=REPORT, text="report"):
        scan_id = self.history.create(ioc, "IPv4", False)
        self.history.start(scan_id)
        self.history.complete(scan_id, report, text)
        return scan_id

    def test_new_database_has_schema_version_one(self):
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 1)

    def test_newer_database_is_rejected(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("PRAGMA user_version=2")
            db.commit()
        with self.assertRaises(ValueError):
            History(self.path)

    def test_records_survive_reopening_the_database(self):
        scan_id = self.add_completed("203.0.113.5")
        reopened = History(self.path)
        scan = reopened.get(scan_id)
        self.assertEqual(scan["ioc"], "203.0.113.5")
        self.assertEqual(scan["status"], "completed")
        self.assertEqual(scan["report"], REPORT)
        self.assertEqual(scan["verdict"], "NO_KNOWN_THREAT")

    def test_missing_id_is_distinguishable(self):
        self.assertIsNone(self.history.get("missing"))
        self.assertIsNone(self.history.export("missing", "json"))

    def test_failed_scan_keeps_error_and_has_no_report(self):
        scan_id = self.history.create("203.0.113.6", "IPv4", False)
        self.history.fail(scan_id, "scan_failed", "The scan could not finish.")
        scan = self.history.get(scan_id)
        self.assertEqual(scan["status"], "failed")
        self.assertEqual(scan["error"]["code"], "scan_failed")
        self.assertIsNone(scan["report"])
        self.assertIsNone(self.history.export(scan_id, "json"))

    def test_incomplete_report_is_stored_with_source_error(self):
        report = {
            "assessment": {"verdict": "UNKNOWN", "score": None},
            "results": [{"provider": "AbuseIPDB", "verdict": "ERROR", "error_code": "timeout"}],
        }
        scan_id = self.add_completed("203.0.113.7", report)
        stored = self.history.get(scan_id)["report"]
        self.assertEqual(stored["results"][0]["error_code"], "timeout")
        self.assertIsNone(self.history.get(scan_id)["score"])

    def test_history_is_newest_first_and_paginated(self):
        ids = [self.add_completed(f"203.0.113.{i}") for i in range(3)]
        page = self.history.list(2, 0)
        self.assertEqual([item["id"] for item in page["items"]], [ids[2], ids[1]])
        self.assertEqual(page["total"], 3)
        self.assertEqual([item["id"] for item in self.history.list(2, 2)["items"]], [ids[0]])
        self.assertNotIn("report", page["items"][0])

    def test_empty_history_returns_zero_items(self):
        self.assertEqual(self.history.list(20, 0)["items"], [])
        self.assertEqual(self.history.list(20, 0)["total"], 0)

    def test_search_filters_by_ioc_and_updates_total(self):
        for ioc in ("203.0.113.5", "203.0.113.50", "198.51.100.7"):
            self.add_completed(ioc)
        result = self.history.list(20, 0, "203.0.113.5")
        self.assertEqual({item["ioc"] for item in result["items"]}, {"203.0.113.5", "203.0.113.50"})
        self.assertEqual(result["total"], 2)
        self.assertEqual(self.history.list(20, 0, "  198.51 ")["total"], 1)
        self.assertEqual(self.history.list(20, 0, "192.0.2.1")["items"], [])
        self.assertEqual(self.history.list(20, 0, "")["total"], 3)

    def test_search_treats_input_as_text_not_sql(self):
        self.add_completed("203.0.113.5")
        self.add_completed("exa_mple.com")
        for term in ("' OR 1=1 --", "%", "x'; DROP TABLE scans; --"):
            self.assertEqual(self.history.list(20, 0, term)["total"], 0)
        self.assertEqual(self.history.list(20, 0, "_")["total"], 1)
        self.assertEqual(self.history.list(20, 0)["total"], 2)

    def test_status_updates_do_not_overwrite_finished_scans(self):
        scan_id = self.add_completed("203.0.113.5")
        self.history.fail(scan_id, "scan_failed", "late failure")
        self.history.complete(scan_id, {"assessment": {"verdict": "X", "score": 1}}, "other")
        scan = self.history.get(scan_id)
        self.assertEqual(scan["status"], "completed")
        self.assertEqual(scan["report"], REPORT)

    def test_unfinished_scans_become_interrupted_on_recovery(self):
        queued = self.history.create("203.0.113.1", "IPv4", False)
        running = self.history.create("203.0.113.2", "IPv4", False)
        self.history.start(running)
        done = self.add_completed("203.0.113.3")
        self.history.interrupt_unfinished()
        self.assertEqual(self.history.get(queued)["status"], "interrupted")
        self.assertEqual(self.history.get(running)["error"]["code"], "interrupted")
        self.assertEqual(self.history.get(done)["status"], "completed")

    def test_export_returns_stored_snapshots(self):
        scan_id = self.add_completed("203.0.113.5", text="Stored text")
        self.assertEqual(json.loads(self.history.export(scan_id, "json")), REPORT)
        self.assertEqual(self.history.export(scan_id, "txt"), "Stored text")


if __name__ == "__main__":
    unittest.main()
