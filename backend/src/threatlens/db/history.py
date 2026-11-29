"""Small SQLite repository with one connection per operation."""

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from threatlens.core.models import utcnow

class History:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.execute("PRAGMA journal_mode=WAL")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > 1:
                raise ValueError("History database needs a newer application version")
            if version == 0:
                migration = Path(__file__).parent / "migrations" / "001_initial.sql"
                db.executescript(
                    "BEGIN IMMEDIATE;\n"
                    + migration.read_text(encoding="utf-8")
                    + "\nPRAGMA user_version=1;\nCOMMIT;"
                )

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def create(self, ioc: str, ioc_type: str, refresh: bool) -> str:
        scan_id = str(uuid4())
        with self.connection() as db:
            db.execute(
                "INSERT INTO scans(id,ioc,ioc_type,refresh,status,submitted_at) "
                "VALUES(?,?,?,?,?,?)",
                (scan_id, ioc, ioc_type, int(refresh), "queued", utcnow()),
            )
        return scan_id

    def start(self, scan_id: str):
        with self.connection() as db:
            db.execute(
                "UPDATE scans SET status='running', started_at=? WHERE id=? AND status='queued'",
                (utcnow(), scan_id),
            )

    def complete(self, scan_id: str, report: dict, report_text: str):
        # Historical snapshots remain readable independently of the core app VERSION.
        payload = json.dumps(report, ensure_ascii=False, allow_nan=False)
        with self.connection() as db:
            db.execute(
                "UPDATE scans SET status='completed', finished_at=?, "
                "report_schema_version=1, report_json=?, report_text=? "
                "WHERE id=? AND status='running'",
                (utcnow(), payload, report_text, scan_id),
            )

    def fail(self, scan_id: str, code: str, message: str):
        with self.connection() as db:
            db.execute(
                "UPDATE scans SET status='failed', finished_at=?, error_code=?, error_message=? "
                "WHERE id=? AND status IN ('queued','running')",
                (utcnow(), code, message, scan_id),
            )