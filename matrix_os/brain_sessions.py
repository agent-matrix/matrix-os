"""Short-lived dashboard logins for one gateway process.

Only a token digest is retained. The digest doubles as a terminal owner distinct
from the ledger identity and from every other login, including access keys.
"""
from __future__ import annotations

import hashlib
import re
import secrets
import threading
import time
from dataclasses import dataclass

IDLE_SECONDS = 15 * 60
LIFETIME_SECONDS = 8 * 60 * 60
CONFIRMED_SECONDS = 10 * 60
MAX_LOGINS = 16


@dataclass
class _Login:
    actor: tuple[str, str]
    idle: float
    deadline: float
    allowance: float = IDLE_SECONDS
    confirmed: float = float("-inf")

    def expired(self, now):
        return now >= min(self.idle, self.deadline)


class DashboardSessions:
    def __init__(self, disconnect, clock=time.monotonic):
        self._disconnect = disconnect
        self._clock = clock
        self._lock = threading.Lock()
        self._logins: dict[bytes, _Login] = {}

    @staticmethod
    def digest(token):
        if not re.fullmatch(r"[a-zA-Z0-9_-]{43}", token):
            return None
        return hashlib.sha256(token.encode("ascii")).digest()

    def issue(self, actor, idle=IDLE_SECONDS):
        token = secrets.token_urlsafe(32)
        victim = None
        with self._lock:
            now = self._clock()
            if len(self._logins) >= MAX_LOGINS:
                victim = min(self._logins, key=lambda k: self._logins[k].idle)
                del self._logins[victim]
            self._logins[self.digest(token)] = _Login(actor, now + idle, now + LIFETIME_SECONDS, idle)
        if victim is not None:
            self._disconnect(victim)
        return token

    def resolve(self, key, *, activity=False):
        with self._lock:
            login = self._logins.get(key)
            if not login:
                return None
            now = self._clock()
            if not login.expired(now):
                if activity:
                    login.idle = now + login.allowance
                return login.actor
            del self._logins[key]
        self._disconnect(key)
        return None

    def revoke(self, key):
        with self._lock:
            login = self._logins.pop(key, None)
        if login:
            self._disconnect(key)

    def extend(self, key):
        """A remembered browser would open a new login anyway, so this one may stay idle as long."""
        with self._lock:
            login = self._logins.get(key)
            if login:
                login.allowance = LIFETIME_SECONDS
                login.idle = self._clock() + LIFETIME_SECONDS

    def confirm(self, key):
        with self._lock:
            if key in self._logins:
                self._logins[key].confirmed = self._clock() + CONFIRMED_SECONDS

    def is_confirmed(self, key):
        with self._lock:
            login = self._logins.get(key)
            return bool(login and self._clock() < login.confirmed)

    def revoke_person(self, name):
        with self._lock:
            keys = [k for k, v in self._logins.items() if v.actor[0] == name]
        for key in keys:
            self.revoke(key)

    def sweep(self, *, shutdown=False):
        # A silent browser or an open output stream may never make another request.
        with self._lock:
            now = self._clock()
            stale = [k for k, v in self._logins.items() if shutdown or v.expired(now)]
            for k in stale:
                del self._logins[k]
        for k in stale:
            self._disconnect(k)


DEVICE_SCHEMA = """
                CREATE TABLE IF NOT EXISTS devices (
                    digest TEXT PRIMARY KEY, name TEXT NOT NULL, proof TEXT NOT NULL,
                    keep INTEGER NOT NULL, created REAL NOT NULL, used REAL NOT NULL
                );
"""
HOUR, DAY = 3600, 86400
MAX_DEVICES = 20


class Devices:
    """Browsers that may open a new login without asking again.

    The browser holds a random value in a cookie that scripts cannot read. It opens
    nothing by itself: the page exchanges it for a short login. Only its digest is
    stored. Changing the person's key or password makes every cookie of theirs useless.
    """

    def __init__(self, connection, proof, clock=time.time):
        self.connection, self.proof, self.clock = connection, proof, clock

    @staticmethod
    def _digest(value):
        if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", value):
            return None
        return hashlib.sha256(value.encode()).hexdigest()

    @staticmethod
    def seconds(keep):
        """(unused for, in total). Without `keep` it also ends when the browser closes."""
        return (7 * DAY, 30 * DAY) if keep else (12 * HOUR, DAY)

    def add(self, name, keep):
        value, now = secrets.token_urlsafe(32), self.clock()
        with self.connection() as db:
            db.execute("DELETE FROM devices WHERE created < ?", (now - 30 * DAY,))
            db.execute("DELETE FROM devices WHERE digest IN (SELECT digest FROM devices WHERE name=? "
                       "ORDER BY used DESC LIMIT -1 OFFSET ?)", (name, MAX_DEVICES - 1))
            db.execute("INSERT INTO devices(digest,name,proof,keep,created,used) VALUES(?,?,?,?,?,?)",
                       (self._digest(value), name, self.proof(name), int(keep), now, now))
        return value

    def open(self, value):
        """The person this browser belongs to, or None."""
        digest, now = self._digest(value), self.clock()
        if digest is None:
            return None
        with self.connection() as db:
            row = db.execute("SELECT name,proof,keep,created,used FROM devices WHERE digest=?", (digest,)).fetchone()
            if row is None:
                return None
            unused, total = self.seconds(row["keep"])
            proof = self.proof(row["name"])
            if (proof is None or not secrets.compare_digest(proof, row["proof"])
                    or now >= row["used"] + unused or now >= row["created"] + total):
                db.execute("DELETE FROM devices WHERE digest=?", (digest,))
                return None
            db.execute("UPDATE devices SET used=? WHERE digest=?", (now, digest))
            return row["name"]

    def remove(self, value):
        digest = self._digest(value)
        if digest:
            with self.connection() as db:
                db.execute("DELETE FROM devices WHERE digest=?", (digest,))

    def remove_person(self, name):
        with self.connection() as db:
            db.execute("DELETE FROM devices WHERE name=?", (name,))
