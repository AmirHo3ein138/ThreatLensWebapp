"""HTTP tests use temporary storage and synthetic provider data only."""

import sqlite3
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from threatlens.core.config import AppConfig
from threatlens.core.detector import IOCType, normalize_ioc
from threatlens.core.engine import Scanner
from threatlens.core.models import Assessment, NetworkContext, ProviderResult, ScanReport, Verdict
from threatlens.db import history as history_module
from threatlens.db.history import History
from threatlens.main import create_app
from threatlens.services.identity import Identity, QuotaExceeded


def report_for(value, *, provider_error=False):
    ioc, kind = normalize_ioc(value)
    return ScanReport(
        ioc=ioc,
        ioc_type=kind.value,
        context=NetworkContext(),
        results=[
            ProviderResult(
                "Fake",
                Verdict.ERROR if provider_error else Verdict.NO_HIT,
                "Synthetic provider response",
            )
        ],
        assessment=Assessment(
            None if provider_error else 0,
            "UNKNOWN" if provider_error else "NO_KNOWN_THREAT",
            {
                "applicable": 1,
                "successful": 0 if provider_error else 1,
                "errors": int(provider_error),
                "skipped": 0,
                "cached": 0,
                "positive": 0,
                "percent": 0 if provider_error else 100,
            },
            [],
            ["Review available evidence."],
        ),
    )


class FakeScanner:
    def __init__(self, config):
        self.config = config
        self.calls = []

    def scan(self, value, **kwargs):
        self.calls.append(value)
        report = report_for(value)
        report.report_day = "2024-01-01"
        return report


class APITests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)
        self.config = AppConfig(
            keys={"virustotal": "PRIVATE_TEST_KEY"}, data_dir=self.path, enrichment=False
        )
        self.network = patch(
            "requests.sessions.Session.request", side_effect=AssertionError("Unexpected network")
        )
        self.network.start()
        self.addCleanup(self.network.stop)

    def client(self, factory=FakeScanner, peer="192.0.2.10", **kwargs):
        app = create_app(config=self.config, scanner_factory=factory, **kwargs)
        return TestClient(app, client=(peer, 50000))

    def register(self, client, username):
        credentials = {"username": username, "password": "a-test-passphrase"}
        result = client.post("/api/auth/register", json=credentials)
        self.assertEqual(result.status_code, 201, result.text)
        self.assertEqual(result.json()["username"], username)
        return credentials

    def scan(self, client, value):
        created = client.post("/api/scans", json={"ioc": value})
        self.assertEqual(created.status_code, 202, created.text)
        job = self.completed(client, created.json()["id"])
        self.assertEqual(job["status"], "completed", job)
        return job

    def completed(self, client, scan_id):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            job = client.get(f"/api/scans/{scan_id}").json()
            if job["status"] in {"completed", "failed", "interrupted"}:
                return job
            time.sleep(0.01)
        self.fail("Scan did not finish")

    def test_scan_history_exports_and_shared_scanner(self):
        with self.client() as client:
            credentials = self.register(client, "alice")
            self.assertEqual(client.get("/api/health").json()["status"], "ok")
            providers = client.get("/api/providers")
            self.assertNotIn("PRIVATE_TEST_KEY", providers.text)
            vt = next(p for p in providers.json() if p["id"] == "virustotal")
            self.assertTrue(vt["configured"])
            first = client.post("/api/scans", json={"ioc": "EXAMPLE[.]COM."})
            self.assertEqual(first.status_code, 202)
            scan_id = first.json()["id"]
            result = self.completed(client, scan_id)
            self.assertEqual(result["status"], "completed")
            self.assertEqual(result["ioc"], "example.com")
            self.assertEqual(result["report"]["assessment"]["verdict"], "NO_KNOWN_THREAT")
            second = client.post("/api/scans", json={"ioc": "8.8.8.8", "refresh": False})
            self.completed(client, second.json()["id"])
            self.assertEqual(len(client.app.state.scans.scanner.calls), 2)
            self.assertEqual(client.app.state.scans.scanner.calls[1], "8.8.8.8")
            history = client.get("/api/scans?limit=1&offset=0").json()
            self.assertEqual(history["total"], 2)
            self.assertEqual(len(history["items"]), 1)
            self.assertNotIn("report", history["items"][0])
            exported = client.get(f"/api/scans/{scan_id}/export?format=json")
            self.assertEqual(exported.json()["ioc"], "example.com")
            self.assertIn("attachment", exported.headers["content-disposition"])
            txt = client.get(f"/api/scans/{scan_id}/export?format=txt")
            self.assertIn("example.com", txt.text)

        with self.client() as client:
            self.assertEqual(client.post("/api/auth/login", json=credentials).status_code, 200)
            self.assertEqual(client.get("/api/scans").json()["total"], 2)
            self.assertEqual(client.get(f"/api/scans/{scan_id}").json()["status"], "completed")

    def test_invalid_and_sensitive_input_never_enters_history(self):
        with self.client() as client:
            client.get("/api/session")
            invalid = [
                {"ioc": "https://example.com/?token=DO_NOT_ECHO"},
                {"ioc": "https://user:DO_NOT_ECHO@example.com"},
                {"ioc": "C:\\private\\DO_NOT_ECHO.txt"},
                {"ioc": "8.8.8.8", "file": "DO_NOT_ECHO"},
                {"ioc": ["DO_NOT_ECHO"]},
                {"ioc": "8.8.8.8", "refresh": "DO_NOT_ECHO"},
                {"ioc": "x" * 8193},
            ]
            for payload in invalid:
                response = client.post("/api/scans", json=payload)
                self.assertEqual(response.status_code, 422)
                self.assertNotIn("DO_NOT_ECHO", response.text)
            self.assertEqual(client.get("/api/scans").json()["total"], 0)
            self.assertEqual(client.get("/api/session").json()["free_remaining"], 3)
            for query in ("limit=101", "limit=0", "offset=-1"):
                self.assertEqual(client.get("/api/scans?" + query).status_code, 422)
            self.assertEqual(client.get("/api/scans/missing").status_code, 404)

    def test_provider_error_is_completed_and_exception_is_sanitized(self):
        class ErrorScanner(FakeScanner):
            def scan(self, value, **kwargs):
                if value == "example.com":
                    raise RuntimeError("PRIVATE_TEST_KEY /private/path")
                return report_for(value, provider_error=True)

        with self.client(ErrorScanner) as client:
            client.get("/api/session")
            partial = client.post("/api/scans", json={"ioc": "8.8.8.8"}).json()
            result = self.completed(client, partial["id"])
            self.assertEqual(result["status"], "completed")
            self.assertEqual(result["report"]["assessment"]["coverage"]["errors"], 1)
            failed = client.post("/api/scans", json={"ioc": "example.com"}).json()
            result = self.completed(client, failed["id"])
            self.assertEqual(result["status"], "failed")
            self.assertNotIn("PRIVATE_TEST_KEY", str(result))
            self.assertNotIn("/private/path", str(result))
            self.assertEqual(client.get(f"/api/scans/{failed['id']}/export").status_code, 409)

    def test_bounded_queue_and_no_pending_report_export(self):
        entered = threading.Event()
        release = threading.Event()

        class BlockingScanner(FakeScanner):
            def scan(self, value, **kwargs):
                entered.set()
                if not release.wait(5):
                    raise RuntimeError("Test worker release timed out")
                return report_for(value)

        with self.client(BlockingScanner, queue_size=1) as client:
            try:
                client.get("/api/session")
                first = client.post("/api/scans", json={"ioc": "8.8.8.8"}).json()
                self.assertTrue(entered.wait(2))
                second = client.post("/api/scans", json={"ioc": "example.com"})
                self.assertEqual(second.status_code, 202)
                self.assertEqual(client.get(f"/api/scans/{first['id']}/export").status_code, 409)
                full = client.post("/api/scans", json={"ioc": "example.org"})
                self.assertEqual(full.status_code, 429)
                self.assertEqual(client.get("/api/session").json()["free_remaining"], 1)
                self.assertEqual(client.get("/api/scans").json()["total"], 2)
            finally:
                release.set()

    def test_recovery_preserves_old_report_versions(self):
        actor = Identity("placeholder", 0, "my-id", "analyst")
        history = History(self.path / "history.sqlite3")
        queued = history.create("example.com", IOCType.DOMAIN.value, actor)
        running = history.create("8.8.8.8", IOCType.IPV4.value, actor)
        history.start(running)
        old = history.create("example.org", IOCType.DOMAIN.value, actor)
        history.start(old)
        old_report = report_for("example.org").to_dict()
        old_report["version"] = "old-version"
        history.complete(old, old_report, "Historical report")
        with self.client() as client:
            from threatlens.api.routes import identify

            client.app.dependency_overrides[identify] = lambda: actor
            for scan_id in (queued, running):
                self.assertEqual(
                    client.get(f"/api/scans/{scan_id}").json()["status"], "interrupted"
                )
            result = client.get(f"/api/scans/{old}").json()
            self.assertEqual(result["report"]["version"], "old-version")
            self.assertEqual(
                client.get(f"/api/scans/{old}/export?format=txt").text, "Historical report"
            )
            self.assertEqual(client.app.state.scans.scanner.calls, [])

    def test_stale_tab_does_not_send_a_private_indicator_as_a_guest_or_another_user(self):
        with self.client() as client:
            scans = "/api/scans"
            payload = {"ioc": "example.org"}
            self.assertEqual(client.post(scans, json=payload).status_code, 401)
            self.register(client, "alice")
            headers = {"X-ThreatLens-Account": "alice"}
            client.post("/api/auth/logout")
            self.assertEqual(client.post(scans, json=payload, headers=headers).status_code, 401)
            self.assertEqual(client.get("/api/session").json()["free_remaining"], 3)
            self.register(client, "bob")
            self.assertEqual(client.post(scans, json=payload, headers=headers).status_code, 401)
            self.assertEqual(client.get(scans).json()["total"], 0)
            self.assertEqual(client.app.state.scans.scanner.calls, [])

    def test_custom_cloud_supplements_automatic_matches_without_entering_cached_evidence(self):
        self.config = AppConfig(keys={}, data_dir=self.path, enrichment=True)
        with self.client(Scanner) as client:
            self.register(client, "alice")
            cloud = {
                "kind": "cloud",
                "label": "Personal hosting",
                "value": "8.8.8.0/24",
                "external_lookup": True,
            }
            client.post("/api/inputs", json=cloud).raise_for_status()
            scanner = client.app.state.scans.scanner
            with (
                patch.object(scanner.clouds, "lookup", return_value=(["Cloudflare"], [])) as lookup,
                patch(
                    "threatlens.core.engine.enrich_ip",
                    return_value={"country_code": "US", "isp": "Example", "asn": "AS123"},
                ),
            ):
                first = self.scan(client, "8.8.8.8")
                self.assertEqual(
                    first["report"]["context"]["infrastructure"],
                    ["Cloudflare", "Custom: Personal hosting"],
                )
                client.post("/api/auth/logout")
                self.register(client, "bob")
                second = self.scan(client, "8.8.8.8")
                self.assertTrue(second["reused"])
                self.assertEqual(second["report"]["context"]["infrastructure"], ["Cloudflare"])
                lookup.assert_called_once()

    def test_guest_cookie_refresh_quota_restart_and_session_revocation(self):
        with self.client() as client:
            response = client.get("/api/session")
            self.assertEqual(response.json()["free_remaining"], 3)
            self.assertIn("HttpOnly", response.headers["set-cookie"])
            browser = client.cookies.get("tl_browser")
            self.assertEqual(client.post("/api/scans", json={"ioc": "!"}).status_code, 422)
            self.assertEqual(client.get("/api/inputs").status_code, 401)
            for remaining in (2, 1, 0):
                self.scan(client, "192.0.2.1")
                self.assertEqual(client.get("/api/session").json()["free_remaining"], remaining)
        with self.client() as client:
            client.cookies.set("tl_browser", browser)
            self.assertEqual(client.get("/api/session").json()["free_remaining"], 0)
            self.assertEqual(client.post("/api/scans", json={"ioc": "8.8.8.8"}).status_code, 401)
            credentials = self.register(client, "alice")
            self.assertEqual(client.get("/api/scans").json()["total"], 3)
            self.scan(client, "example.org")
            cookie = client.cookies.get("tl_session")
            client.post("/api/auth/logout")
            client.cookies.set("tl_session", cookie)
            self.assertEqual(client.get("/api/scans").json()["total"], 0)
            self.assertEqual(client.post("/api/scans", json={"ioc": "8.8.8.8"}).status_code, 401)
            client.cookies.clear()
            wrong = {**credentials, "password": "incorrect-password"}
            self.assertEqual(client.post("/api/auth/login", json=wrong).status_code, 401)
            self.assertEqual(client.post("/api/auth/login", json=credentials).status_code, 200)
            self.assertEqual(client.get("/api/scans").json()["total"], 4)
            with client.app.state.scans.history.connection() as db:
                db.execute("UPDATE sessions SET expires_at=0")
            self.assertIsNone(client.get("/api/session").json()["username"])

    def test_clearing_cookies_keeps_source_limit_but_never_shares_ownership(self):
        with self.client() as client:
            client.get("/api/session")
            first = self.scan(client, "example.com")
            self.scan(client, "example.org")
            client.cookies.clear()
            self.assertEqual(client.get("/api/session").json()["free_remaining"], 1)
            self.assertEqual(client.get("/api/scans").json()["total"], 0)
            self.assertEqual(client.get(f"/api/scans/{first['id']}/export").status_code, 404)
            self.scan(client, "example.net")
            self.register(client, "alice")
            self.assertEqual(client.get("/api/scans").json()["total"], 1)
            self.assertEqual(client.get(f"/api/scans/{first['id']}").status_code, 404)
            self.scan(client, "example.com")
            self.assertEqual(client.post("/api/auth/logout").json()["free_remaining"], 0)

        with self.client(peer="::ffff:192.0.2.10") as client:
            self.assertEqual(client.get("/api/session").json()["free_remaining"], 0)
            self.assertEqual(
                client.post("/api/scans", json={"ioc": "example.net"}).status_code, 401
            )
            self.assertEqual(client.get("/api/scans").json()["total"], 0)
            with client.app.state.scans.history.connection() as db:
                rows = db.execute("SELECT digest,used FROM guest_ips").fetchall()
                self.assertEqual(len(rows), 1)
                self.assertEqual(len(rows[0]["digest"]), 64)
                self.assertEqual(rows[0]["used"], 3)
                # The refused submission rolled back the new browser's charge.
                self.assertEqual(db.execute("SELECT sum(used) FROM guests").fetchone()[0], 3)

    def test_browser_and_ip_limits_are_independent_across_network_changes(self):
        with self.client() as client:
            client.get("/api/session")
            browser = client.cookies.get("tl_browser")
            self.scan(client, "example.org")
            self.scan(client, "example.org")
        with self.client(peer="2001:db8::1") as client:
            client.cookies.set("tl_browser", browser)
            self.assertEqual(client.get("/api/session").json()["free_remaining"], 1)
            self.scan(client, "example.org")
            self.assertEqual(
                client.post("/api/scans", json={"ioc": "example.org"}).status_code, 401
            )
        with self.client(peer="2001:db8:0:0::1") as client:
            self.assertEqual(client.get("/api/session").json()["free_remaining"], 2)
        with self.client(peer="192.0.2.11") as client:
            self.assertEqual(client.get("/api/session").json()["free_remaining"], 3)

    def test_direct_mode_rejects_forwarded_headers_and_denies_credit_to_unknown_peers(self):
        with self.client(peer="127.0.0.1") as client:
            client.get("/api/session")
            for name in ("X-Forwarded-For", "X-Real-IP", "Forwarded"):
                response = client.post(
                    "/api/scans", json={"ioc": "example.com"}, headers={name: "192.0.2.22"}
                )
                self.assertEqual(response.status_code, 400)
            self.scan(client, "example.com")
        with self.client(peer="::1") as client:
            self.assertEqual(client.get("/api/session").json()["free_remaining"], 2)
        with self.client(peer="unknown") as client:
            self.assertEqual(client.get("/api/session").json()["free_remaining"], 0)
            self.assertEqual(
                client.post("/api/scans", json={"ioc": "example.org"}).status_code, 401
            )
            self.register(client, "alice")
            self.scan(client, "example.org")

    def test_concurrent_browsers_share_three_credits_and_roll_back_all_refusals(self):
        with self.client() as client:
            service = client.app.state.scans
            actors = [service.accounts.identify(None, None, "192.0.2.10")[0] for _ in range(9)]

            def submit(actor):
                try:
                    service.history.create("example.org", "Domain", actor)
                    return 1
                except QuotaExceeded:
                    return 0

            with ThreadPoolExecutor(max_workers=6) as pool:
                self.assertEqual(sum(pool.map(submit, actors)), 3)
            with service.history.connection() as db:
                self.assertEqual(db.execute("SELECT count(*) FROM scans").fetchone()[0], 3)
                self.assertEqual(db.execute("SELECT sum(used) FROM guests").fetchone()[0], 3)
                self.assertEqual(db.execute("SELECT used FROM guest_ips").fetchone()[0], 3)

    def test_previous_browser_usage_survives_v2_upgrade_without_guessing_an_ip(self):
        from threatlens.services.identity import digest

        migrations = Path(history_module.__file__).parent / "migrations"
        db = sqlite3.connect(self.path / "history.sqlite3")
        try:
            for name in ("001_initial.sql", "002_accounts.sql"):
                db.executescript((migrations / name).read_text(encoding="utf-8"))
            db.execute("PRAGMA user_version=2")
            db.execute("INSERT INTO guests VALUES(?,2)", (digest("old-cookie"),))
            db.commit()
        finally:
            db.close()
        with self.client() as client:
            client.cookies.set("tl_browser", "old-cookie")
            self.assertEqual(client.get("/api/session").json()["free_remaining"], 1)
            self.scan(client, "example.com")
            client.cookies.clear()
            self.assertEqual(client.get("/api/session").json()["free_remaining"], 2)

    def test_missing_ip_key_cannot_silently_reset_existing_limits(self):
        with self.client() as client:
            client.get("/api/session")
            self.scan(client, "example.com")
        (self.path / "guest-ip.key").unlink()
        with self.assertRaisesRegex(RuntimeError, "Restore guest-ip.key"), self.client():
            pass

    def test_concurrent_guest_charges_are_atomic(self):
        with self.client() as client:
            service = client.app.state.scans
            actor, _ = service.accounts.identify(None, None, "192.0.2.10")

            def submit(_):
                try:
                    service.history.create("8.8.8.8", "IPv4", actor)
                    return 1
                except QuotaExceeded:
                    return 0

            with ThreadPoolExecutor(max_workers=6) as pool:
                self.assertEqual(sum(pool.map(submit, range(9))), 3)
            self.assertEqual(service.history.list(actor.owner, 10, 0)["total"], 3)

    def test_shared_rolling_expiry_personal_rules_and_history_isolation(self):
        class Provider:
            name = "Synthetic"
            SUPPORTED_TYPES = {IOCType.IPV4, IOCType.IPV6, IOCType.URL}
            calls = 0

            def collect(self, kind, ioc):
                self.calls += 1
                return ProviderResult(self.name, Verdict.NO_HIT, "Synthetic evidence")

        provider = Provider()

        def factory(config):
            return Scanner(config, providers=[provider])

        with self.client(factory) as client:
            alice = self.register(client, "alice")
            inputs = "/api/inputs"
            policy = {
                "label": "Private A",
                "kind": "asset",
                "value": "8.8.8.0/24",
                "external_lookup": True,
                "notes": "private note",
            }
            created = client.post(inputs, json=policy)
            self.assertEqual(created.status_code, 201)
            path = inputs + "/" + created.json()["id"]
            self.assertEqual(client.post(inputs, json=policy).status_code, 409)
            cloud = {**policy, "kind": "cloud", "label": "A cloud"}
            self.assertEqual(client.post(inputs, json=cloud).status_code, 201)
            clock = [1000]
            service = client.app.state.scans
            service.reports.cache.clock = lambda: clock[0]
            service.scanner.cache.clock = lambda: clock[0]
            first = self.scan(client, "8.8.8.8")
            self.assertIn("Custom: A cloud", first["report"]["context"]["infrastructure"])
            self.assertIn("private note", str(first))
            client.post("/api/auth/logout")
            self.register(client, "bob")
            self.assertEqual(client.get(inputs).json(), [])
            self.assertEqual(client.put(path, json=policy).status_code, 404)
            self.assertEqual(client.delete(path).status_code, 404)
            for tail in ("", "/export?format=json", "/export?format=txt"):
                self.assertEqual(client.get("/api/scans/" + first["id"] + tail).status_code, 404)
            clock[0] += 86399
            with patch("threatlens.core.engine.local_day", return_value="2099-01-02"):
                second = self.scan(client, "8[.]8.8.8")
            self.assertTrue(second["reused"])
            self.assertEqual(second["report"]["created_at"], first["report"]["created_at"])
            self.assertNotEqual(second["id"], first["id"])
            self.assertNotIn("private note", str(second))
            self.assertNotIn("Custom: A cloud", str(second))
            self.assertEqual(provider.calls, 1)
            self.assertEqual(client.get("/api/scans?q=8.8").json()["total"], 1)
            self.assertEqual(client.get("/api/scans?q=other").json()["total"], 0)
            self.assertEqual(
                client.post("/api/scans", json={"ioc": "8.8.8.8", "refresh": True}).status_code, 422
            )
            clock[0] += 1
            self.assertFalse(self.scan(client, "8.8.8.8")["reused"])
            self.assertEqual(provider.calls, 2)
            client.post("/api/auth/logout")
            client.post("/api/auth/login", json=alice)
            self.assertEqual(
                client.put(path, json={**policy, "external_lookup": False}).status_code, 200
            )
            restricted = self.scan(client, "8.8.8.8")
            self.assertFalse(restricted["report"]["context"]["external_allowed"])
            self.assertEqual(restricted["report"]["results"][0]["verdict"], "SKIPPED")
            self.assertEqual(provider.calls, 2)
            self.assertEqual(client.delete(path).status_code, 204)

    def test_input_validation_saved_ioc_ipv6_and_restricted_url(self):
        with self.client(Scanner) as client:
            self.register(client, "alice")
            input_url = "/api/inputs"
            rule = {"kind": "cloud", "label": "Private cloud", "value": "2001:db8::/32"}
            for invalid in (
                {**rule, "value": "10.0.0.3/24"},
                {**rule, "kind": "unknown"},
                {**rule, "label": "  "},
                {**rule, "value": "bad"},
                {**rule, "kind": "ioc", "value": "https://example.com/?token=PRIVATE"},
            ):
                result = client.post(input_url, json=invalid)
                self.assertEqual(result.status_code, 422)
                self.assertNotIn("PRIVATE", result.text)
            self.assertEqual(client.post(input_url, json=rule).status_code, 201)
            saved = client.post(
                input_url, json={"kind": "ioc", "label": "A", "value": "EXAMPLE[.]org"}
            )
            self.assertEqual(saved.json()["value"], "example.org")
            report = self.scan(client, "https://[2001:db8::1]/")["report"]
            self.assertIn("Custom: Private cloud", report["context"]["infrastructure"])
            self.assertFalse(report["context"]["external_allowed"])

    def test_v1_history_is_preserved_without_assigning_to_a_stranger(self):
        path = self.path / "history.sqlite3"
        migration = Path(history_module.__file__).parent / "migrations" / "001_initial.sql"
        db = sqlite3.connect(path)
        db.executescript(migration.read_text() + "\nPRAGMA user_version=1;")
        db.execute(
            "INSERT INTO scans(id,ioc,ioc_type,status,submitted_at) VALUES('old','example.com','Domain','completed','then')"
        )
        db.commit()
        db.close()
        with self.client() as client:
            self.register(client, "alice")
            self.assertEqual(client.get("/api/scans/old").status_code, 404)
            with client.app.state.scans.history.connection() as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM scans").fetchone()[0], 1)

    def test_external_origin_host_and_spa_boundary(self):
        dist = self.path / "frontend"
        dist.mkdir()
        (dist / "index.html").write_text("<html>Local frontend</html>", encoding="utf-8")
        with self.client(frontend_dist=dist) as client:
            self.assertEqual(client.get("/").status_code, 200)
            self.assertIn("Local frontend", client.get("/history/deep-link").text)
            self.assertEqual(client.get("/missing.js").status_code, 404)
            self.assertEqual(client.get("/api/missing").status_code, 404)
            self.assertEqual(
                client.get("/api/health", headers={"Host": "evil.example"}).status_code, 400
            )
            response = client.post(
                "/api/scans", json={"ioc": "8.8.8.8"}, headers={"Origin": "https://evil.example"}
            )
            self.assertEqual(response.status_code, 403)
            self.assertEqual(client.get("/api/scans").json()["total"], 0)


if __name__ == "__main__":
    unittest.main()
