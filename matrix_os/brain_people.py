"""People and assistants that the operator manages in the dashboard.

Operators come only from MATRIX_BRAIN_IDENTITIES: nobody can become one here, and no
change here can lock the operator out. Everyone else from that setting can be paused
and have permissions taken away. People added here get a random key, shown once; only
its digest is stored. Names are never given out twice, so the history stays true.
When these rules can't be read, only operators get in.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import threading
import time

ROLES = ("engineer", "verifier")
PERMISSIONS = {"engineer": ("knowledge", "servers"), "verifier": ("knowledge",)}
MAX_PEOPLE = 50
SEEN_SECONDS = 600
NAME = re.compile(r"[a-z0-9][a-z0-9-]{1,31}")

SCHEMA = """
                CREATE TABLE IF NOT EXISTS people (
                    name TEXT PRIMARY KEY, role TEXT NOT NULL, digest TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'active', knowledge INTEGER NOT NULL DEFAULT 1,
                    servers INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
                CREATE TABLE IF NOT EXISTS people_log (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT, operator TEXT NOT NULL, name TEXT NOT NULL,
                    change TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
                CREATE TABLE IF NOT EXISTS last_seen (name TEXT PRIMARY KEY, at TEXT NOT NULL);
"""
WORDS = {"knowledge": "search your documents", "servers": "ask for your servers"}


class PeopleError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


class People:
    def __init__(self, connection, settings):
        """`settings`: name -> (role, digest) from MATRIX_BRAIN_IDENTITIES."""
        self.connection, self.settings = connection, settings
        self.lock = threading.RLock()
        self._rows = None
        self._seen, self._stored = {}, {}

    def rows(self):
        with self.lock:
            if self._rows is None:
                with self.connection() as db:
                    found = db.execute("SELECT name,role,digest,status,knowledge,servers,created_at FROM people").fetchall()
                    seen = db.execute("SELECT name,at FROM last_seen").fetchall()
                self._rows = {r["name"]: {k: r[k] for k in ("role", "digest", "status", "knowledge", "servers", "created_at")}
                              for r in found}
                self._seen = {**{r["name"]: r["at"] for r in seen}, **self._seen}
            return self._rows

    def _row(self, name):
        """The rules for a name, with the defaults for somebody from the settings."""
        row = self.rows().get(name)
        if name in self.settings:
            role = self.settings[name][0]
            return {"status": "active", "knowledge": 1, "servers": 1, "created_at": None, **(row or {}), "role": role, "digest": ""}
        return row

    def match(self, digest):
        """The person added here whose key this is."""
        found = None
        for name, row in self.rows().items():
            if name not in self.settings and row["digest"] and row["status"] != "removed" \
                    and hmac.compare_digest(digest, bytes.fromhex(row["digest"])):
                found = name
        return found

    def role(self, name):
        row = self._row(name)
        return row["role"] if row and row["status"] == "active" else None

    def active(self, name):
        return self.role(name) is not None

    def digest(self, name):
        row = self._row(name)
        return bytes.fromhex(row["digest"]) if row and row["status"] == "active" and row["digest"] else None

    def may(self, name, permission):
        row = self._row(name)
        return bool(row and row["status"] == "active" and permission in PERMISSIONS.get(row["role"], ()) and row[permission])

    def names(self, role):
        everyone = {n for n in self.settings} | set(self.rows())
        return sorted(n for n in everyone if self.settings.get(n, ("",))[0] != "operator" and self.role(n) == role)

    def touch(self, name):
        """Remember that somebody was here. Written at most every ten minutes, and never in the way."""
        now = time.time()
        with self.lock:
            self._seen[name] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now))
            if now - self._stored.get(name, 0) < SEEN_SECONDS:
                return
            self._stored[name], at = now, self._seen[name]
        try:
            with self.connection() as db:
                db.execute("INSERT INTO last_seen(name,at) VALUES(?,?) ON CONFLICT(name) DO UPDATE SET at=excluded.at", (name, at))
        except Exception:   # only the "last used" time would be lost
            pass

    def _one(self, name):
        row = self._row(name)
        return {"name": name, "role": row["role"], "status": row["status"], "last_used": self._seen.get(name),
                "from_settings": name in self.settings, "created_at": row["created_at"],
                "permissions": {p: bool(row[p]) for p in PERMISSIONS[row["role"]]}}

    def overview(self):
        names = [n for n in set(self.settings) | set(self.rows()) if self.settings.get(n, ("",))[0] != "operator"]
        people = [self._one(n) for n in names if self._row(n)["status"] != "removed"]
        with self.connection() as db:
            log = db.execute("SELECT operator,name,change,created_at FROM people_log ORDER BY seq DESC LIMIT 50").fetchall()
        return {"people": sorted(people, key=lambda p: (p["role"], p["name"])),
                "log": [{k: r[k] for k in ("operator", "name", "change", "created_at")} for r in log]}

    def _save(self, operator, name, row, change):
        with self.lock:
            with self.connection() as db:
                db.execute("INSERT INTO people(name,role,digest,status,knowledge,servers) VALUES(?,?,?,?,?,?) "
                           "ON CONFLICT(name) DO UPDATE SET digest=excluded.digest,status=excluded.status,"
                           "knowledge=excluded.knowledge,servers=excluded.servers",
                           (name, row["role"], row["digest"], row["status"], int(row["knowledge"]), int(row["servers"])))
                db.execute("INSERT INTO people_log(operator,name,change) VALUES(?,?,?)", (operator, name, change))
            self._rows = None

    @staticmethod
    def _key():
        key = secrets.token_urlsafe(32)
        return key, hashlib.sha256(key.encode()).hexdigest()

    def add(self, operator, name, role, permissions):
        if not isinstance(name, str) or not NAME.fullmatch(name):
            raise PeopleError("Use 2 to 32 small letters, digits or hyphens for the name.")
        if role not in ROLES:
            raise PeopleError("Choose what this person does.")
        rights = self._rights(role, permissions)
        with self.lock:
            if name in self.settings or name in self.rows():
                raise PeopleError("This name is or was in use. Choose another one, so the history stays clear.", 409)
            if sum(r["status"] != "removed" for r in self.rows().values()) >= MAX_PEOPLE:
                raise PeopleError("There are too many people. Remove someone first.", 409)
            key, digest = self._key()
            self._save(operator, name, {"role": role, "digest": digest, "status": "active", "knowledge": 0, "servers": 0, **rights},
                       "added as " + role)
        return {"name": name, "key": key}

    @staticmethod
    def _rights(role, permissions):
        if not isinstance(permissions, dict) or set(permissions) != set(PERMISSIONS[role]) \
                or any(not isinstance(v, bool) for v in permissions.values()):
            raise PeopleError("These permissions don't fit this role.")
        return {k: int(v) for k, v in permissions.items()}

    def _known(self, name):
        row = self._row(name) if isinstance(name, str) else None
        if row is None or row["role"] == "operator" or row["status"] == "removed":
            raise PeopleError("This person is not in the list any more.", 404)
        return dict(row)

    def update(self, operator, name, active, permissions):
        if not isinstance(active, bool):
            raise PeopleError("Choose whether the access is on.")
        with self.lock:
            row = self._known(name)
            rights, notes = self._rights(row["role"], permissions), []
            status = "active" if active else "paused"
            if status != row["status"]:
                notes.append("access turned " + ("on" if active else "off"))
            notes += [("may " if v else "may no longer ") + WORDS[k] for k, v in rights.items() if v != int(row[k])]
            if notes:
                self._save(operator, name, {**row, **rights, "status": status}, ", ".join(notes))
        return bool(notes)

    def renew(self, operator, name):
        with self.lock:
            row = self._known(name)
            if name in self.settings:
                raise PeopleError("This key is kept in the Space's settings. Change it there.", 409)
            key, digest = self._key()
            self._save(operator, name, {**row, "digest": digest}, "new key, the old one stopped working")
        return {"name": name, "key": key}

    def remove(self, operator, name):
        with self.lock:
            row = self._known(name)
            if name in self.settings:
                raise PeopleError("This person is listed in the Space's settings. Turn the access off instead.", 409)
            self._save(operator, name, {**row, "digest": "", "status": "removed"}, "removed")
