"""Local accounts and opaque browser credentials for the loopback web application."""

import hashlib
import hmac
import ipaddress
import os
import secrets
import sqlite3
import threading
import time
from collections import deque
from dataclasses import dataclass
from uuid import uuid4

from threatlens.core.models import utcnow

GUEST_LIMIT = 3
SESSION_LIFETIME = 12 * 60 * 60
GUEST_LIFETIME = 365 * 24 * 60 * 60


def digest(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def _load_ip_key(history) -> bytes:
    """Called while ScanService holds the exclusive data directory lock."""
    path = history.path.parent / "guest-ip.key"
    try:
        key = path.read_bytes()
    except FileNotFoundError:
        with history.connection() as db:
            if db.execute("SELECT 1 FROM guest_ips LIMIT 1").fetchone():
                raise RuntimeError("Restore guest-ip.key from the history backup.") from None
        key = secrets.token_bytes(32)
        with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as file:
            file.write(key)
    if len(key) != 32:
        raise RuntimeError("Invalid guest-ip.key. Restore the original key.")
    return key


def _ip_digest(key: bytes, peer: str | None) -> str | None:
    try:
        address = ipaddress.ip_address(peer or "")
    except ValueError:
        return None
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
        address = address.ipv4_mapped
    # The local app can be reached over either address family on the same host.
    if address.is_loopback:
        address = ipaddress.ip_address("127.0.0.1")
    return hmac.new(key, address.packed, hashlib.sha256).hexdigest()


def password_hash(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    key = hashlib.scrypt(
        password.encode(), salt=bytes.fromhex(salt), n=32768, r=8, p=3, maxmem=67108864
    )
    return f"{salt}:{key.hex()}"


class SignInFailed(Exception):
    pass


class SignInThrottled(Exception):
    pass


class UsernameTaken(Exception):
    pass


class QuotaExceeded(Exception):
    pass


@dataclass(frozen=True)
class Identity:
    guest: str
    used: int
    user_id: str | None = None
    username: str | None = None
    ip_digest: str | None = None

    @property
    def owner(self):
        return "user:" + self.user_id if self.user_id else "guest:" + self.guest

    def public(self):
        return {
            "username": self.username,
            "free_limit": GUEST_LIMIT,
            "free_remaining": None if self.user_id else GUEST_LIMIT - self.used,
        }


class Accounts:
    def __init__(self, history):
        self.history = history
        self._ip_key = _load_ip_key(history)
        self._attempts = deque()
        self._lock = threading.Lock()
        self._slots = threading.BoundedSemaphore(2)

    def identify(self, guest_cookie, session_cookie, peer):
        """Return the identity and a new browser cookie only when one is needed."""
        ip_digest = _ip_digest(self._ip_key, peer)
        guest_hash = digest(guest_cookie or "")
        new_cookie = None
        with self.history.connection() as db:
            row = db.execute("SELECT used FROM guests WHERE digest=?", (guest_hash,)).fetchone()
            if row is None:
                new_cookie = secrets.token_urlsafe(32)
                guest_hash = digest(new_cookie)
                db.execute("INSERT INTO guests(digest) VALUES(?)", (guest_hash,))
            source = db.execute(
                "SELECT used FROM guest_ips WHERE digest=?", (ip_digest,)
            ).fetchone()
            # Missing client addresses cannot claim guest credit. Login still works.
            used = max(row["used"] if row else 0, source["used"] if source else 0)
            user = None
            if session_cookie:
                user = db.execute(
                    "SELECT u.id,u.username FROM sessions s JOIN users u ON u.id=s.user_id "
                    "WHERE s.digest=? AND s.expires_at>?",
                    (digest(session_cookie), time.time()),
                ).fetchone()
        return Identity(
            guest_hash,
            used if ip_digest else GUEST_LIMIT,
            user["id"] if user else None,
            user["username"] if user else None,
            ip_digest,
        ), new_cookie

    def authenticate(self, actor, username, password, *, register):
        now = time.time()
        with self._lock:
            while self._attempts and self._attempts[0][0] <= now - 300:
                self._attempts.popleft()
            if (
                len(self._attempts) >= 60
                or sum(
                    name == username.lower() or guest == actor.guest
                    for _, name, guest in self._attempts
                )
                >= 10
            ):
                raise SignInThrottled
            self._attempts.append((now, username.lower(), actor.guest))

        with self.history.connection() as db:
            user = db.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        with self._slots:
            if register:
                hashed = password_hash(password)
                user_id = str(uuid4())
            else:
                stored = user["password_hash"] if user else "00" * 16 + ":"
                candidate = password_hash(password, stored.split(":")[0])
                if not hmac.compare_digest(stored, candidate) or not user:
                    raise SignInFailed
                user_id = user["id"]
                username = user["username"]

        session = secrets.token_urlsafe(32)
        with self.history.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            if register:
                try:
                    db.execute(
                        "INSERT INTO users VALUES(?,?,?,?)", (user_id, username, hashed, utcnow())
                    )
                except sqlite3.IntegrityError:
                    raise UsernameTaken from None
            # Transfer only the current guest's history. A later account on this
            # browser cannot see a previous account's scans or annotations.
            db.execute("UPDATE scans SET owner=? WHERE owner=?", ("user:" + user_id, actor.owner))
            db.execute("DELETE FROM sessions WHERE expires_at<=?", (now,))
            db.execute(
                "INSERT INTO sessions VALUES(?,?,?)",
                (digest(session), user_id, int(now) + SESSION_LIFETIME),
            )
        return Identity(actor.guest, actor.used, user_id, username, actor.ip_digest), session

    def logout(self, cookie):
        with self.history.connection() as db:
            db.execute("DELETE FROM sessions WHERE digest=?", (digest(cookie or ""),))
