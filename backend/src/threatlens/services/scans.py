"""One bounded queue and one long-lived scanner for a local application."""

import logging
import queue
import threading

from filelock import FileLock

from threatlens.core.detector import IOCType, normalize_ioc
from threatlens.core.engine import Scanner
from threatlens.core.reporting import compact
from threatlens.core.security import sensitive_url
from threatlens.db.history import History
from threatlens.services.identity import Accounts
from threatlens.services.reports import Reports

logger = logging.getLogger("threatlens.web")


class QueueFull(Exception):
    pass


class ScanService:
    def __init__(self, config, *, scanner_factory=Scanner, queue_size=16):
        if queue_size < 1:
            raise ValueError("Queue size must be positive")
        self.config = config
        config.data_dir.mkdir(parents=True, exist_ok=True)
        # One process owns provider quota state for this data directory.
        self._instance_lock = FileLock(str(config.data_dir / "web.lock"), timeout=0)
        self._instance_lock.acquire()
        try:
            self.history = History(config.data_dir / "history.sqlite3")
            self.scanner = scanner_factory(config)
            self.accounts = Accounts(self.history)
            self.reports = Reports(config, self.scanner, self.history)
            self.history.interrupt_unfinished()
        except Exception:
            self._instance_lock.release()
            raise
        self._queue = queue.Queue(maxsize=queue_size)
        self._submit_lock = threading.Lock()
        self._stopping = threading.Event()
        self._worker = threading.Thread(target=self._run, name="threatlens-scan", daemon=True)
        self._worker.start()

    def submit(self, value: str, actor):
        try:
            ioc, ioc_type = normalize_ioc(value)
            if ioc_type == IOCType.URL and sensitive_url(ioc):
                raise ValueError("Sensitive URL")
        except (ValueError, UnicodeError):
            raise ValueError("Enter a valid IP, domain, URL or hash without credentials.") from None
        with self._submit_lock:
            if self._stopping.is_set() or self._queue.full():
                raise QueueFull
            scan_id = self.history.create(ioc, ioc_type.value, actor)
            self._queue.put_nowait((scan_id, ioc, ioc_type, actor.user_id))
        return {"id": scan_id, "status": "queued"}

    def _run(self):
        while not self._stopping.is_set():
            try:
                scan_id, ioc, ioc_type, user_id = self._queue.get(timeout=0.1)
            except queue.Empty:
                continue
            try:
                self.history.start(scan_id)
                report = self.reports.lookup(ioc, ioc_type, user_id)
                self.history.complete(scan_id, report.to_dict(), compact(report))
            except Exception:
                # Do not expose URLs, keys, paths or raw exceptions in diagnostics.
                logger.error("Scan failed; diagnostic details omitted")
                try:
                    self.history.fail(
                        scan_id, "scan_failed", "The scan could not finish. Retry the scan."
                    )
                except Exception:
                    logger.error("Unable to update scan history; diagnostic details omitted")
            finally:
                self._queue.task_done()

    def close(self):
        with self._submit_lock:
            self._stopping.set()
        # Finish the active bounded provider calls; leave pending jobs interrupted.
        self._worker.join()
        try:
            self.history.interrupt_unfinished()
        finally:
            self._instance_lock.release()
