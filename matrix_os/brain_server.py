"""Private Matrix OS collaboration gateway.

This is a message/evidence ledger, not the cognitive kernel's execution API.
No endpoint executes code, calls remote services, approves deployments or
advances a CognitiveKernelV2 run. Only the operator can create a scoped task.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import sqlite3
import threading
from contextlib import contextmanager

from . import libsql_http
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

LABEL = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}\Z")
SHA = re.compile(r"[0-9a-f]{40}\Z")
ROLES = {"operator", "engineer", "verifier"}
MAX_BODY = 32_768
MAX_TEXT = 8_000


class Rejected(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def json_object(raw):
    def unique(pairs):
        result = {}
        for k, v in pairs:
            if k in result:
                raise ValueError("duplicate key")
            result[k] = v
        return result

    data = json.loads(raw, object_pairs_hook=unique)
    if not isinstance(data, dict):
        raise ValueError("object required")
    return data


def label(value):
    if not isinstance(value, str) or not LABEL.fullmatch(value):
        raise Rejected(400, "invalid identifier")
    return value


def text(value, limit=MAX_TEXT):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise Rejected(400, "invalid text")
    return value


def fields(body, keys):
    if not isinstance(body, dict) or set(body) != set(keys):
        raise Rejected(400, "unexpected or missing fields")


class Identities:
    """Explicit, distinct server-side credentials; no default admin token."""

    def __init__(self, raw="{}"):
        self.entries = {}
        tokens = set()
        for name, spec in json_object(raw).items():
            label(name)
            fields(spec, {"role", "token"})
            role, token = spec["role"], spec["token"]
            if (not isinstance(role, str) or role not in ROLES
                    or not isinstance(token, str) or not token.isascii()
                    or len(token) < 32 or len(token) > 256 or token in tokens
                    or any(not 33 <= ord(c) <= 126 for c in token)):
                raise ValueError("each identity needs a distinct strong token and valid role")
            tokens.add(token)
            self.entries[name] = (role, hashlib.sha256(token.encode()).digest())

    def authenticate(self, authorization, matrix_token=None):
        """Check a gateway token.

        On a private Hugging Face Space the platform itself needs the
        caller's HF token in `Authorization`, so the gateway token travels in
        `X-Matrix-Token` there. Elsewhere `Authorization: Bearer` still works.
        If `X-Matrix-Token` is present it is the only credential considered.
        """
        if matrix_token is not None:
            token = matrix_token
        elif isinstance(authorization, str) and authorization.startswith("Bearer "):
            token = authorization[7:]
        else:
            raise Rejected(401, "authentication required")
        if not isinstance(token, str) or not token or len(token) > 300:
            raise Rejected(401, "authentication required")
        supplied = hashlib.sha256(token.encode()).digest()
        match = None
        for name, (role, digest) in self.entries.items():
            if hmac.compare_digest(supplied, digest):
                match = (name, role)
        if match is None:
            raise Rejected(401, "authentication required")
        return match

    def role(self, name):
        return self.entries.get(name, (None, None))[0]


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


SCHEMA = """
                CREATE TABLE IF NOT EXISTS tasks (
                    id TEXT PRIMARY KEY, owner TEXT NOT NULL, engineer TEXT NOT NULL,
                    verifier TEXT NOT NULL, goal TEXT NOT NULL, target TEXT NOT NULL,
                    status TEXT NOT NULL, commit_sha TEXT, implementation_event TEXT
                );
                CREATE TABLE IF NOT EXISTS events (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT UNIQUE NOT NULL,
                    task_id TEXT NOT NULL REFERENCES tasks(id), actor TEXT NOT NULL,
                    kind TEXT NOT NULL, payload TEXT NOT NULL, status TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
"""


class Ledger:
    """Append-only task ledger in SQLite: a local file, or Turso (libSQL) when
    `remote=(url, token)` is given. Remote mode serializes all ledger access
    in this process (one writer), keeping BEGIN IMMEDIATE semantics simple."""

    def __init__(self, filename, identities, remote=None):
        self.filename = str(filename)
        self.identities = identities
        self.remote = remote
        self._remote_lock = threading.Lock()
        self._schema_ready = False
        if remote is None:
            if self.filename == ":memory:":
                raise ValueError("use a file-backed ledger")
            Path(self.filename).parent.mkdir(parents=True, exist_ok=True)
            self._ensure_schema()
        else:
            try:
                self._ensure_schema()
            except sqlite3.Error:
                pass  # retried on first use; requests answer 503 until reachable

    def _open(self):
        if self.remote is None:
            db = sqlite3.connect(self.filename, timeout=5)
            db.row_factory = sqlite3.Row
            return db
        return libsql_http.Connection(*self.remote)

    def _ensure_schema(self):
        if self._schema_ready:
            return
        db = self._open()
        try:
            db.executescript(SCHEMA)
            db.commit()
        finally:
            db.close()
        self._schema_ready = True

    @contextmanager
    def connection(self):
        if self.remote is None:
            with self._session() as db:
                yield db
            return
        with self._remote_lock:
            self._ensure_schema()
            with self._session() as db:
                yield db

    @contextmanager
    def _session(self):
        db = self._open()
        db.execute("PRAGMA foreign_keys = ON")
        try:
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def _visible(row, actor):
        name, role = actor
        return name in (row["owner"], row["engineer"], row["verifier"])

    def _task(self, db, task_id, actor):
        row = db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        if row is None or not self._visible(row, actor):
            raise Rejected(404, "task not found")
        return row

    @staticmethod
    def _event(db, task_id, event_id, actor, kind, payload, status):
        db.execute(
            "INSERT INTO events(id,task_id,actor,kind,payload,status) VALUES(?,?,?,?,?,?)",
            (event_id, task_id, actor[0], kind, canonical(payload), status),
        )
        return {"event_id": event_id, "task_id": task_id, "status": status, "duplicate": False}

    @staticmethod
    def _existing(db, task_id, event_id, actor, kind, payload):
        row = db.execute("SELECT * FROM events WHERE id=?", (event_id,)).fetchone()
        if row is None:
            return None
        if (row["task_id"], row["actor"], row["kind"], row["payload"]) != (
            task_id, actor[0], kind, canonical(payload)
        ):
            raise Rejected(409, "event id already used")
        return {"event_id": event_id, "task_id": task_id,
                "status": row["status"], "duplicate": True}

    def create(self, actor, payload):
        if actor[1] != "operator":
            raise Rejected(403, "operator required")
        fields(payload, {"id", "event_id", "goal", "target", "engineer", "verifier"})
        task_id, event_id = label(payload["id"]), label(payload["event_id"])
        goal, target = text(payload["goal"]), text(payload["target"], 512)
        engineer, verifier = label(payload["engineer"]), label(payload["verifier"])
        if (self.identities.role(engineer) != "engineer"
                or self.identities.role(verifier) != "verifier"
                or len({actor[0], engineer, verifier}) != 3):
            raise Rejected(400, "distinct registered worker and verifier required")
        status = "awaiting_implementation"
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = self._existing(db, task_id, event_id, actor, "create", payload)
            if existing:
                return existing
            if db.execute("SELECT 1 FROM tasks WHERE id=?", (task_id,)).fetchone():
                raise Rejected(409, "task id already used")
            db.execute(
                "INSERT INTO tasks(id,owner,engineer,verifier,goal,target,status) VALUES(?,?,?,?,?,?,?)",
                (task_id, actor[0], engineer, verifier, goal, target, status),
            )
            return self._event(db, task_id, event_id, actor, "create", payload, status)

    def update(self, actor, task_id, kind, payload):
        label(task_id)
        if kind == "implementation":
            fields(payload, {"event_id", "commit", "summary"})
        elif kind == "verification":
            fields(payload, {"event_id", "implementation_event", "commit", "outcome", "summary"})
        elif kind == "cancel":
            fields(payload, {"event_id", "summary"})
        else:
            raise Rejected(404, "unknown action")
        event_id = label(payload["event_id"])
        text(payload["summary"])
        if kind != "cancel":
            if not isinstance(payload["commit"], str) or not SHA.fullmatch(payload["commit"]):
                raise Rejected(400, "full lowercase commit SHA required")
        if kind == "verification":
            label(payload["implementation_event"])
            if payload["outcome"] not in ("PASS", "FAIL", "BLOCKED"):
                raise Rejected(400, "invalid verification outcome")

        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            row = self._task(db, task_id, actor)
            expected = {"implementation": ("engineer", row["engineer"]),
                        "verification": ("verifier", row["verifier"]),
                        "cancel": ("operator", row["owner"])}[kind]
            if actor != (expected[1], expected[0]):
                raise Rejected(403, "not assigned to action")
            existing = self._existing(db, task_id, event_id, actor, kind, payload)
            if existing:
                return existing

            if kind == "implementation":
                if row["status"] not in ("awaiting_implementation", "needs_repair"):
                    raise Rejected(409, "task cannot accept implementation")
                status = "awaiting_qa"
                db.execute(
                    "UPDATE tasks SET status=?,commit_sha=?,implementation_event=? WHERE id=?",
                    (status, payload["commit"], event_id, task_id),
                )
            elif kind == "verification":
                if (row["status"] != "awaiting_qa"
                        or row["commit_sha"] != payload["commit"]
                        or row["implementation_event"] != payload["implementation_event"]):
                    raise Rejected(409, "verification does not match active implementation")
                status = {"PASS":"qa_passed", "FAIL":"needs_repair", "BLOCKED":"qa_blocked"}[payload["outcome"]]
                db.execute("UPDATE tasks SET status=? WHERE id=?", (status, task_id))
            else:
                if row["status"] in ("qa_passed", "cancelled"):
                    raise Rejected(409, "task already terminal")
                status = "cancelled"
                db.execute("UPDATE tasks SET status=? WHERE id=?", (status, task_id))
            return self._event(db, task_id, event_id, actor, kind, payload, status)

    def read(self, actor, task_id):
        with self.connection() as db:
            task = dict(self._task(db, label(task_id), actor))
            history = db.execute(
                "SELECT seq,id,actor,kind,payload,status,created_at FROM events "
                "WHERE task_id=? ORDER BY seq", (task_id,),
            ).fetchall()
            task["events"] = [{**dict(row), "payload": json.loads(row["payload"])} for row in history]
            task["evidence_trust"] = "participant-reported"
            return task

    def list(self, actor, after=""):
        if after:
            label(after)
        with self.connection() as db:
            rows = db.execute(
                "SELECT * FROM tasks WHERE (owner=? OR engineer=? OR verifier=?) AND id>? "
                "ORDER BY id LIMIT 101",
                (actor[0], actor[0], actor[0], after),
            ).fetchall()
            return {"tasks": [dict(row) for row in rows[:100]],
                    "next_after": rows[99]["id"] if len(rows) > 100 else None}


# This public static page contains no task body, agent identity, or service
# secret; ledger data is fetched client-side with the operator's token.
from . import brain_monitor, brain_systems  # noqa: E402
from .brain_ui import INDEX  # noqa: E402

# The Space UI is framed by huggingface.co; everything else stays same-origin.
HTML_HEADERS = {
    "Content-Security-Policy": ("default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
                                "connect-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'none'; "
                                "frame-ancestors 'self' https://huggingface.co https://*.hf.space"),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


def make_server(identities, ledger, host="127.0.0.1", port=7860):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass  # never log authorization headers or task content

        def setup(self):
            super().setup()
            self.connection.settimeout(10)

        def reply(self, body, status=200, content_type="application/json"):
            data = (body.encode() if isinstance(body, str)
                    else json.dumps(body, ensure_ascii=False).encode())
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            if content_type.startswith("text/html"):
                self.send_header("Content-Security-Policy", HTML_HEADERS["Content-Security-Policy"])
                self.send_header("Referrer-Policy", HTML_HEADERS["Referrer-Policy"])
            else:
                self.send_header("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(data)

        def request_body(self):
            if self.headers.get("Transfer-Encoding"):
                raise Rejected(400, "transfer encoding not supported")
            if self.headers.get("Content-Type", "").split(";")[0].strip().lower() != "application/json":
                raise Rejected(415, "application/json required")
            try:
                size = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                raise Rejected(400, "invalid content length") from None
            if not 0 < size <= MAX_BODY:
                raise Rejected(413, "body size limit")
            raw = self.rfile.read(size)
            if len(raw) != size:
                raise Rejected(400, "incomplete body")
            try:
                return json_object(raw)
            except (ValueError, UnicodeError):
                raise Rejected(400, "invalid JSON") from None

        def handle_route(self, method):
            parsed = urlsplit(self.path)
            path = parsed.path
            if method == "GET" and path in ("/", "/monitor"):  # /monitor opens the Activity view
                return self.reply(INDEX, content_type="text/html; charset=utf-8")
            if method == "GET" and path in ("/api/session", "/api/services", "/api/workflows"):
                name, role = identities.authenticate(self.headers.get("Authorization"),
                                                     self.headers.get("X-Matrix-Token"))
                if path == "/api/services":
                    return self.reply(brain_systems.services())
                if path == "/api/workflows":
                    return self.reply(brain_systems.workflows())
                session = {"name": name, "role": role}
                if role == "operator":  # to assign a new task
                    session["people"] = {r: sorted(n for n, (x, _d) in identities.entries.items() if x == r)
                                         for r in ("engineer", "verifier")}
                return self.reply(session)
            if method == "GET" and path == "/api/monitor":
                # Project-wide telemetry: operators only.
                _name, role = identities.authenticate(self.headers.get("Authorization"),
                                                      self.headers.get("X-Matrix-Token"))
                if role != "operator":
                    raise Rejected(403, "monitor is restricted to operators")
                return self.reply(brain_monitor.snapshot())
            if method == "GET" and path == "/api/health":
                return self.reply({"service": "matrix-os-brain", "status":
                                   "ready" if identities.entries else "locked",
                                   "execution_enabled": False})
            # Explicit route allowlist. Do not mount Matrix OS's local /api/run.
            if path == "/v1/tasks" or path.startswith("/v1/tasks/"):
                actor = identities.authenticate(self.headers.get("Authorization"),
                                                self.headers.get("X-Matrix-Token"))
                if path == "/v1/tasks":
                    if method == "GET":
                        query = parse_qs(parsed.query, keep_blank_values=True)
                        if set(query) - {"after"} or len(query.get("after", [])) > 1:
                            raise Rejected(400, "invalid query")
                        return self.reply(ledger.list(actor, query.get("after", [""])[0]))
                    if method == "POST":
                        return self.reply(ledger.create(actor, self.request_body()), 200)
                parts = path.split("/")
                if method == "GET" and len(parts) == 4:
                    return self.reply(ledger.read(actor, parts[3]))
                if method == "POST" and len(parts) == 5:
                    return self.reply(ledger.update(actor, parts[3], parts[4], self.request_body()))
            raise Rejected(404, "not found")

        def dispatch(self, method):
            try:
                self.handle_route(method)
            except Rejected as exc:
                self.reply({"error": str(exc)}, exc.status)
            except (ValueError, UnicodeError, TimeoutError):
                self.reply({"error": "invalid request"}, 400)
            except sqlite3.Error:
                self.reply({"error": "ledger unavailable"}, 503)

        def do_GET(self):
            self.dispatch("GET")

        def do_POST(self):
            self.dispatch("POST")

    return ThreadingHTTPServer((host, port), Handler)


def main():
    identities = Identities(os.getenv("MATRIX_BRAIN_IDENTITIES", "{}"))
    remote = None
    if os.getenv("TURSO_DATABASE_URL"):
        remote = (os.environ["TURSO_DATABASE_URL"], os.getenv("TURSO_AUTH_TOKEN", ""))
        if not remote[1]:
            raise SystemExit("TURSO_AUTH_TOKEN is required when TURSO_DATABASE_URL is set")
    ledger = Ledger(os.getenv("MATRIX_BRAIN_DB", ".matrix/brain.sqlite3"), identities, remote)
    server = make_server(identities, ledger,
                         os.getenv("MATRIX_BRAIN_HOST", "127.0.0.1"),
                         int(os.getenv("PORT", "7860")))
    try:
        server.serve_forever()
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
