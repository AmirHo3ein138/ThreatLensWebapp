"""Fill a history database with synthetic scans for UI development and demos.

Usage (from the repository root, with the backend installed):
    python scripts/seed_demo_history.py [--path data/history.sqlite3] [--force]

All IPs come from documentation ranges (RFC 5737) and all source data is made
up. No provider is contacted.
"""

import argparse
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from threatlens.core.models import (
    Assessment,
    NetworkContext,
    ProviderResult,
    ScanReport,
    Verdict,
)
from threatlens.db.history import History

SOURCES = ("VirusTotal", "AbuseIPDB")

# (IP, outcome, days ago). Outcomes: malicious, clean, partial, failed.
DEMO_SCANS = (
    ("203.0.113.10", "malicious", 0),
    ("198.51.100.23", "clean", 0),
    ("192.0.2.44", "partial", 0),
    ("203.0.113.10", "malicious", 1),
    ("198.51.100.77", "clean", 2),
    ("192.0.2.9", "failed", 3),
    ("203.0.113.250", "clean", 5),
)


def build_report(ioc: str, outcome: str) -> ScanReport:
    if outcome == "malicious":
        results = [
            ProviderResult(
                "VirusTotal", Verdict.MALICIOUS, "Synthetic: 12 engines flagged this IP"
            ),
            ProviderResult(
                "AbuseIPDB", Verdict.SUSPICIOUS, "Synthetic: 40 abuse reports"
            ),
        ]
        score, verdict, successful, errors = 85, "HIGH_RISK", 2, 0
    elif outcome == "partial":
        results = [
            ProviderResult("VirusTotal", Verdict.NO_HIT, "Synthetic: no reports found"),
            ProviderResult(
                "AbuseIPDB",
                Verdict.ERROR,
                "Synthetic: source timed out",
                error_code="timeout",
            ),
        ]
        score, verdict, successful, errors = None, "UNKNOWN", 1, 1
    else:
        results = [
            ProviderResult("VirusTotal", Verdict.NO_HIT, "Synthetic: no reports found"),
            ProviderResult("AbuseIPDB", Verdict.NO_HIT, "Synthetic: no reports found"),
        ]
        score, verdict, successful, errors = 0, "NO_KNOWN_THREAT", 2, 0
    coverage = {
        "applicable": len(SOURCES),
        "successful": successful,
        "errors": errors,
        "skipped": 0,
        "cached": 0,
        "positive": 2 if outcome == "malicious" else 0,
        "percent": successful * 100 // len(SOURCES),
    }
    return ScanReport(
        ioc=ioc,
        ioc_type="IPv4",
        context=NetworkContext(address=ioc),
        results=results,
        assessment=Assessment(score, verdict, coverage, [], ["Synthetic demo record."]),
    )


def backdate(history: History, scan_id: str, days: int):
    moment = (datetime.now(UTC) - timedelta(days=days)).isoformat()
    with history.connection() as db:
        db.execute(
            "UPDATE scans SET submitted_at=?, started_at=?, finished_at=? WHERE id=?",
            (moment, moment, moment, scan_id),
        )


def seed(history: History) -> int:
    for ioc, outcome, days_ago in DEMO_SCANS:
        scan_id = history.create(ioc, "IPv4", False)
        history.start(scan_id)
        if outcome == "failed":
            history.fail(
                scan_id, "scan_failed", "Synthetic: the scan could not finish."
            )
        else:
            history.complete(
                scan_id, build_report(ioc, outcome).to_dict(), f"Demo report {ioc}"
            )
        if days_ago:
            backdate(history, scan_id, days_ago)
    return len(DEMO_SCANS)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--path", default="data/history.sqlite3", type=Path)
    parser.add_argument(
        "--force", action="store_true", help="add records even if history exists"
    )
    args = parser.parse_args(argv)
    history = History(args.path)
    if history.list(1, 0)["total"] and not args.force:
        print("History already has records; use --force to add demo records anyway.")
        return 1
    print(f"Added {seed(history)} synthetic scans to {args.path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())