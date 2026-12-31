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
MAX_LOGINS = 16


@dataclass
class _Login:
    actor: tuple[str, str]
    idle: float
    deadline: float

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

    def issue(self, actor):
        token = secrets.token_urlsafe(32)
        victim = None
        with self._lock:
            now = self._clock()
            if len(self._logins) >= MAX_LOGINS:
                victim = min(self._logins, key=lambda k: self._logins[k].idle)
                del self._logins[victim]
            self._logins[self.digest(token)] = _Login(actor, now + IDLE_SECONDS, now + LIFETIME_SECONDS)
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
                    login.idle = now + IDLE_SECONDS
                return login.actor
            del self._logins[key]
        self._disconnect(key)
        return None

    def revoke(self, key):
        with self._lock:
            login = self._logins.pop(key, None)
        if login:
            self._disconnect(key)

    def sweep(self, *, shutdown=False):
        # A silent browser or an open output stream may never make another request.
        with self._lock:
            now = self._clock()
            stale = [k for k, v in self._logins.items() if shutdown or v.expired(now)]
            for k in stale:
                del self._logins[k]
        for k in stale:
            self._disconnect(k)
