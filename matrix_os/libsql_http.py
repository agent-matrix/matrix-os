"""Minimal libSQL (Turso) client over the Hrana-over-HTTP v2 protocol.

Standard library only, so the Brain gateway keeps no third-party runtime
dependencies. It implements just the subset of the sqlite3 connection API
the ledger uses: execute(...).fetchone()/fetchall() with mapping rows,
executescript, commit, rollback and close.

One Connection is one Hrana stream: the server returns a "baton" with each
response and the next request must send it back, so statements issued
between BEGIN and COMMIT run in the same server-side transaction.

Errors are raised as sqlite3.OperationalError subclasses, so callers that
already handle sqlite3.Error keep failing closed.
"""
from __future__ import annotations

import base64
import json
import sqlite3
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import Request, urlopen

TIMEOUT = 10


class LibsqlError(sqlite3.OperationalError):
    pass


def http_url(url: str) -> str:
    """libsql://host -> https://host (http:// and https:// pass through)."""
    parts = urlsplit(url)
    if parts.scheme == "libsql":
        parts = parts._replace(scheme="https")
    if parts.scheme not in ("https", "http") or not parts.netloc:
        raise ValueError("TURSO_DATABASE_URL must be libsql://, https:// or http://")
    return urlunsplit((parts.scheme, parts.netloc, "", "", ""))


def _arg(value):
    if value is None:
        return {"type": "null"}
    if isinstance(value, bool):
        return {"type": "integer", "value": str(int(value))}
    if isinstance(value, int):
        return {"type": "integer", "value": str(value)}
    if isinstance(value, float):
        return {"type": "float", "value": value}
    if isinstance(value, (bytes, bytearray)):
        return {"type": "blob", "base64": base64.b64encode(bytes(value)).decode()}
    return {"type": "text", "value": str(value)}


def _value(cell):
    kind = cell.get("type")
    if kind == "null":
        return None
    if kind == "integer":
        return int(cell["value"])
    if kind == "float":
        return float(cell["value"])
    if kind == "blob":
        return base64.b64decode(cell.get("base64", ""))
    return cell.get("value")


class Cursor:
    def __init__(self, rows, rowcount=-1, lastrowid=None):
        self._rows = rows
        self.rowcount = rowcount
        self.lastrowid = lastrowid

    def fetchone(self):
        return self._rows.pop(0) if self._rows else None

    def fetchall(self):
        rows, self._rows = self._rows, []
        return rows


class Connection:
    def __init__(self, url: str, auth_token: str, timeout: float = TIMEOUT):
        if not auth_token:
            raise ValueError("TURSO_AUTH_TOKEN is required")
        self._base = http_url(url)
        self._token = auth_token
        self._timeout = timeout
        self._baton = None
        self._in_tx = False
        self._closed = False

    # -- transport -----------------------------------------------------
    def _pipeline(self, requests):
        if self._closed:
            raise LibsqlError("connection closed")
        body = json.dumps({"baton": self._baton, "requests": requests}).encode()
        req = Request(self._base + "/v2/pipeline", data=body, method="POST", headers={
            "Authorization": "Bearer " + self._token,
            "Content-Type": "application/json",
        })
        try:
            with urlopen(req, timeout=self._timeout) as resp:
                data = json.loads(resp.read().decode())
        except HTTPError as exc:
            raise LibsqlError(f"libsql HTTP {exc.code}") from None
        except (URLError, HTTPException, TimeoutError, OSError, ValueError) as exc:
            raise LibsqlError(f"libsql unreachable: {type(exc).__name__}") from None
        self._baton = data.get("baton")
        if data.get("base_url"):
            self._base = http_url(data["base_url"])
        results = data.get("results") or []
        if len(results) != len(requests):
            raise LibsqlError("libsql: malformed pipeline response")
        for res in results:
            if res.get("type") == "error":
                err = res.get("error") or {}
                raise LibsqlError(f"libsql: {err.get('code') or 'error'}: {err.get('message', '')}")
        return [res.get("response") or {} for res in results]

    # -- sqlite3-like API ----------------------------------------------
    def execute(self, sql, params=()):
        stmt = {"sql": sql, "args": [_arg(p) for p in params], "want_rows": True}
        (resp,) = self._pipeline([{"type": "execute", "stmt": stmt}])
        result = resp.get("result") or {}
        cols = [c.get("name") for c in result.get("cols", [])]
        rows = [dict(zip(cols, (_value(cell) for cell in row))) for row in result.get("rows", [])]
        head = sql.lstrip().split(None, 1)[0].upper() if sql.strip() else ""
        if head == "BEGIN":
            self._in_tx = True
        elif head in ("COMMIT", "END", "ROLLBACK"):
            self._in_tx = False
        last = result.get("last_insert_rowid")
        return Cursor(rows, result.get("affected_row_count", -1), int(last) if last is not None else None)

    def executescript(self, sql):
        self._pipeline([{"type": "sequence", "sql": sql}])

    def commit(self):
        if self._in_tx:
            self.execute("COMMIT")

    def rollback(self):
        if self._in_tx:
            try:
                self.execute("ROLLBACK")
            finally:
                self._in_tx = False

    def close(self):
        if self._closed:
            return
        try:
            if self._baton is not None:
                self._pipeline([{"type": "close"}])
        except LibsqlError:
            pass
        finally:
            self._closed = True
