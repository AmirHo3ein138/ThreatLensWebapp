"""Small SQLite repository with one connection per operation."""

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from threatlens.core.models import utcnow
from threatlens.services.identity import GUEST_LIMIT, QuotaExceeded


class History:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.execute("PRAGMA journal_mode=WAL")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            migrations = ("001_initial.sql", "002_accounts.sql", "003_guest_ips.sql")
            if version > len(migrations):
                raise ValueError("History database needs a newer application version")
            for number, name in enumerate(migrations, start=1):
                if version < number:
                    migration = Path(__file__).parent / "migrations" / name
                    db.executescript(
                        "BEGIN IMMEDIATE;\n"
                        + migration.read_text(encoding="utf-8")
                        + f"\nPRAGMA user_version={number};\nCOMMIT;"
                    )

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def create(self, ioc: str, ioc_type: str, actor) -> str:
        scan_id = str(uuid4())
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            if actor.user_id is None:
                charged = db.execute(
                    "UPDATE guests SET used=used+1 WHERE digest=? AND used<?",
                    (actor.guest, GUEST_LIMIT),
                )
                if not charged.rowcount or not actor.ip_digest:
                    raise QuotaExceeded
                # Both counters and the scan must commit together, even across browsers.
                source = db.execute(
                    "INSERT INTO guest_ips(digest,used) VALUES(?,1) "
                    "ON CONFLICT(digest) DO UPDATE SET used=used+1 WHERE used<?",
                    (actor.ip_digest, GUEST_LIMIT),
                )
                if not source.rowcount:
                    raise QuotaExceeded
            db.execute(
                "INSERT INTO scans(id,ioc,ioc_type,owner,status,submitted_at) VALUES(?,?,?,?,?,?)",
                (scan_id, ioc, ioc_type, actor.owner, "queued", utcnow()),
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

    def interrupt_unfinished(self):
        with self.connection() as db:
            db.execute(
                "UPDATE scans SET status='interrupted', finished_at=?, "
                "error_code='interrupted', error_message=? "
                "WHERE status IN ('queued','running')",
                (utcnow(), "The application stopped before this scan completed. Retry the scan."),
            )

    @staticmethod
    def _public(row, *, include_report=True):
        if row is None:
            return None
        result = {
            key: row[key]
            for key in (
                "id",
                "ioc",
                "ioc_type",
                "status",
                "submitted_at",
                "started_at",
                "finished_at",
            )
        }
        result["error"] = (
            {"code": row["error_code"], "message": row["error_message"]}
            if row["error_code"]
            else None
        )
        report = json.loads(row["report_json"]) if row["report_json"] else None
        result["verdict"] = report["assessment"]["verdict"] if report else None
        result["score"] = report["assessment"]["score"] if report else None
        result["reused"] = bool(report and report.get("reused"))
        if include_report:
            result["report"] = report
        return result

    def get(self, scan_id: str, owner: str):
        with self.connection() as db:
            row = db.execute(
                "SELECT * FROM scans WHERE id=? AND owner=?", (scan_id, owner)
            ).fetchone()
        return self._public(row)

    def list(self, owner: str, limit: int, offset: int, query=""):
        where = " WHERE owner=? AND instr(lower(ioc),lower(?))>0"
        with self.connection() as db:
            db.execute("BEGIN")
            total = db.execute("SELECT COUNT(*) FROM scans" + where, (owner, query)).fetchone()[0]
            rows = db.execute(
                "SELECT * FROM scans"
                + where
                + " ORDER BY submitted_at DESC, id DESC LIMIT ? OFFSET ?",
                (owner, query, limit, offset),
            ).fetchall()
        return {
            "items": [self._public(row, include_report=False) for row in rows],
            "total": total,
            "limit": limit,
            "offset": offset,
        }

    def export(self, scan_id: str, owner: str, format: str):
        with self.connection() as db:
            row = db.execute(
                "SELECT status,report_json,report_text FROM scans WHERE id=? AND owner=?",
                (scan_id, owner),
            ).fetchone()
        if row is None:
            return None
        if row["status"] != "completed":
            raise ValueError("This scan has no completed report.")
        return row["report_json"] if format == "json" else row["report_text"]
