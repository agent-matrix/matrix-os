"""Private Matrix OS gateway: the dashboard, its task ledger, chat and SSH terminal.

The ledger is not the cognitive kernel's execution API: no ledger endpoint
executes code, approves deployments or advances a CognitiveKernelV2 run, and
only the operator can create a scoped task. The one way to act on a machine is
the operator's SSH terminal (brain_terminal), which needs the server's own key
for every connection and never stores it. An assistant can run commands only
after the operator approves it there, for a limited time (brain_access).

The single exception is /api/pilot, which answers 404 unless MATRIX_PILOT=1.
There the operator can approve one run of the fixed hello-v1 profile and later
accept or reject its evidence (matrix_os.pilot). It accepts no goal, plan or
command from the request, and it never publishes or deploys.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import threading
import time
from contextlib import contextmanager

from . import brain_access, brain_auth, brain_people, libsql_http
from .brain_sessions import DEVICE_SCHEMA, LIFETIME_SECONDS, DashboardSessions, Devices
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
        self.people = None   # the operator's changes to everyone else, see brain_people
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
        if match is None and self.people:
            name = self.people.match(supplied)
            match = (name, self.people.rows()[name]["role"]) if name else None
        if match is None:
            raise Rejected(401, "authentication required")
        if match[1] != "operator" and self.people and not self.people.active(match[0]):
            raise Rejected(401, "this access is turned off")
        return match

    def role(self, name):
        role = self.entries.get(name, (None, None))[0]
        return role if role == "operator" or not self.people else self.people.role(name)

    def names(self, role):
        return self.people.names(role) if self.people else sorted(n for n, (x, _d) in self.entries.items() if x == role)

    def may(self, name, permission):
        return self.role(name) == "operator" or not self.people or self.people.may(name, permission)

    def proof(self, name):
        """Changes whenever this person's key, role or dashboard password changes."""
        role = self.role(name)
        digest = self.entries[name][1] if name in self.entries else self.people.digest(name) if self.people else None
        if role is None or digest is None:
            return None
        password = os.getenv("MATRIX_ADMIN_PASSWORD_HASH", "") if role == "operator" else ""
        return hashlib.sha256(digest + role.encode() + b"\0" + password.encode()).hexdigest()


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
                CREATE TABLE IF NOT EXISTS servers (
                    id TEXT PRIMARY KEY, owner TEXT NOT NULL, name TEXT NOT NULL,
                    host TEXT NOT NULL, port INTEGER NOT NULL, username TEXT NOT NULL,
                    fingerprint TEXT NOT NULL, last_used_at TEXT
                );
                CREATE TABLE IF NOT EXISTS knowledge_sources (
                    id TEXT PRIMARY KEY, kind TEXT NOT NULL, value TEXT NOT NULL,
                    status TEXT NOT NULL, note TEXT NOT NULL DEFAULT '',
                    documents INTEGER NOT NULL DEFAULT 0, passages INTEGER NOT NULL DEFAULT 0,
                    synced_at TEXT
                );
                CREATE TABLE IF NOT EXISTS chats (
                    id TEXT PRIMARY KEY, owner TEXT NOT NULL, title TEXT NOT NULL,
                    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
                CREATE TABLE IF NOT EXISTS chat_messages (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT, chat_id TEXT NOT NULL REFERENCES chats(id),
                    role TEXT NOT NULL, content TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
""" + brain_access.SCHEMA + DEVICE_SCHEMA + brain_people.SCHEMA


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

    def task_activity(self, actor):
        """Latest events for the caller's tasks, without the evidence payloads."""
        with self.connection() as db:
            rows = db.execute(
                "SELECT e.task_id,e.actor,e.kind,e.status,e.created_at,t.target "
                "FROM events e JOIN tasks t ON t.id=e.task_id "
                "WHERE t.owner=? OR t.engineer=? OR t.verifier=? "
                "ORDER BY e.seq DESC LIMIT 12",
                (actor[0], actor[0], actor[0]),
            ).fetchall()
            return {"items": [dict(row) for row in rows]}


def terminal_size(body):
    cols, rows = body["cols"], body["rows"]
    if not all(type(v) is int and 2 <= v <= 500 for v in (cols, rows)):
        raise Rejected(400, "invalid terminal size")
    return cols, rows


class Workspace:
    """Saved servers and chats in the ledger's database. Each person sees only their own."""

    def __init__(self, ledger, knowledge):
        self.connection = ledger.connection
        self.knowledge = knowledge

    def servers(self, owner):
        with self.connection() as db:
            rows = db.execute("SELECT id,name,host,port,username,fingerprint,last_used_at FROM servers "
                              "WHERE owner=? ORDER BY name", (owner,)).fetchall()
            return [{k: r[k] for k in ("id", "name", "host", "port", "username", "fingerprint", "last_used_at")}
                    for r in rows]

    def server(self, owner, server_id):
        for row in self.servers(owner):
            if row["id"] == server_id:
                return row
        raise Rejected(404, "server not found")

    def add_server(self, owner, body):
        fields(body, {"name", "host", "port", "username", "fingerprint"})
        name, host, user = text(body["name"], 80), text(body["host"], 253).strip(), text(body["username"], 64).strip()
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.:_-]*", host) or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.@-]*", user):
            raise Rejected(400, "invalid server address or user name")
        brain_terminal.check_port(body["port"])
        if not re.fullmatch(r"SHA256:[A-Za-z0-9+/]{43}", text(body["fingerprint"], 80)):
            raise Rejected(400, "invalid fingerprint")
        server_id = secrets.token_hex(8)
        with self.connection() as db:
            db.execute("INSERT INTO servers(id,owner,name,host,port,username,fingerprint) VALUES(?,?,?,?,?,?,?)",
                       (server_id, owner, name.strip(), host, body["port"], user, body["fingerprint"]))
        return {"id": server_id}

    def remove_server(self, owner, server_id):
        with self.connection() as db:
            db.execute("DELETE FROM servers WHERE id=? AND owner=?", (server_id, owner))
        return {"removed": True}

    def used(self, server_id):
        with self.connection() as db:
            db.execute("UPDATE servers SET last_used_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id=?", (server_id,))

    def chats(self, owner):
        with self.connection() as db:
            rows = db.execute("SELECT id,title,updated_at FROM chats WHERE owner=? "
                              "ORDER BY updated_at DESC LIMIT 100", (owner,)).fetchall()
            return [{"id": r["id"], "title": r["title"], "updated_at": r["updated_at"]} for r in rows]

    def _owned(self, db, owner, chat_id):
        if db.execute("SELECT id FROM chats WHERE id=? AND owner=?", (chat_id, owner)).fetchone() is None:
            raise Rejected(404, "chat not found")

    def messages(self, owner, chat_id):
        with self.connection() as db:
            self._owned(db, owner, chat_id)
            rows = db.execute("SELECT role,content,created_at FROM chat_messages WHERE chat_id=? ORDER BY seq",
                              (chat_id,)).fetchall()
            return [{"role": r["role"], "content": r["content"], "created_at": r["created_at"]} for r in rows]

    def send(self, owner, body):
        """Ask Matrix AI, then save question and answer together: a failed
        question leaves nothing behind and can simply be sent again."""
        use_knowledge = body.pop("knowledge", False) is True
        fields(body, {"chat", "message"})
        message, chat_id = text(body["message"], brain_chat.MAX_MESSAGE).strip(), body["chat"]
        history = self.messages(owner, label(chat_id)) if chat_id else []
        hits, missing = [], ""
        if use_knowledge and not brain_chat.small_talk(message):
            try:
                hits = self.knowledge.search(brain_chat.search_text(
                    message, [m["content"] for m in history if m["role"] == "user"]))
            except brain_knowledge.KnowledgeError:
                missing = ", without your knowledge, which could not be searched"
        new_id = chat_id or secrets.token_hex(8)
        answer, by = brain_chat.reply(history, message, hits, new_id)
        by += missing
        with self.connection() as db:
            if chat_id:
                self._owned(db, owner, chat_id)
            else:
                chat_id = new_id
                db.execute("INSERT INTO chats(id,owner,title) VALUES(?,?,?)",
                           (chat_id, owner, " ".join(message.split())[:60]))
            for role, content in (("user", message), ("assistant", answer)):
                db.execute("INSERT INTO chat_messages(chat_id,role,content) VALUES(?,?,?)", (chat_id, role, content))
            db.execute("UPDATE chats SET updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id=?", (chat_id,))
        return {"chat": chat_id, "answer": answer, "by": by}

    def remove_chat(self, owner, chat_id):
        with self.connection() as db:
            self._owned(db, owner, chat_id)
            db.execute("DELETE FROM chat_messages WHERE chat_id=?", (chat_id,))
            db.execute("DELETE FROM chats WHERE id=?", (chat_id,))
        return {"removed": True}


# This public static page contains no task body, agent identity, or service
# secret; ledger data is fetched client-side with an access key or a short-lived login.
from . import brain_chat, brain_connectors, brain_knowledge, brain_lab, brain_monitor, brain_settings, brain_systems, brain_terminal  # noqa: E402
from . import pilot as pilot_module  # noqa: E402
from .brain_ui import INDEX  # noqa: E402
from .mcp import error as mcp_error, respond as mcp_respond  # noqa: E402

STATIC = Path(__file__).with_name("static")
STATIC_FILES = {"xterm.js": "text/javascript", "addon-fit.js": "text/javascript", "xterm.css": "text/css",
                "marked.umd.js": "text/javascript", "purify.min.js": "text/javascript",
                "LICENSES.txt": "text/plain"}
# Only the page's own script and the files above may run: with a terminal in
# the page, injected script must not get anywhere.
SCRIPT_HASH = base64.b64encode(hashlib.sha256(
    INDEX.split("<script>", 1)[1].split("</script>", 1)[0].encode()).digest()).decode()

# The Space UI is framed by huggingface.co; everything else stays same-origin.
HTML_HEADERS = {
    "Content-Security-Policy": ("default-src 'none'; style-src 'self' 'unsafe-inline'; "
                                f"script-src 'self' 'sha256-{SCRIPT_HASH}'; "
                                "connect-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'none'; "
                                "frame-ancestors 'self' https://huggingface.co https://*.hf.space"),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


pilot_lock = threading.Lock()
PILOT_FIELDS = ("run_id", "created_at", "updated_at", "requested_by", "status", "verdict", "stage",
                "needs_reconciliation", "workflow", "settlement", "calibration", "review", "steps")


REPAIR_FIELDS = ("id", "created_at", "updated_at", "repository", "file", "base_commit", "state", "seeded", "coder",
                 "patch", "patch_ref", "steps", "decision", "repaired_commit", "matches_original")


def repair_view(record):
    return {key: record[key] for key in REPAIR_FIELDS if key in record}


def pilot_view(record):
    """What the dashboard shows of a run. Service identifiers stay on the server."""
    return {key: record[key] for key in PILOT_FIELDS if key in record}


def make_server(identities, ledger, host="127.0.0.1", port=7860):
    knowledge, terminals = brain_knowledge.Engine(ledger), brain_terminal.Terminals()
    desk = brain_access.AccessDesk(ledger.connection)
    workspace = Workspace(ledger, knowledge)
    people = identities.people = brain_people.People(ledger.connection, identities.entries)
    admin = brain_auth.AdminLogin(identities)
    sessions = DashboardSessions(terminals.disconnect)
    devices = Devices(ledger.connection, identities.proof)
    # This flag is outside the hash-pinned script. Never render operator details.
    index = INDEX.replace('data-password="false"', 'data-password="true"', 1) if admin.enabled else INDEX

    class Gateway(ThreadingHTTPServer):
        def service_actions(self):
            sessions.sweep()

        def server_close(self):
            sessions.sweep(shutdown=True)
            super().server_close()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass  # never log authorization headers or task content

        def setup(self):
            super().setup()
            self.connection.settimeout(10)

        def reply(self, body, status=200, content_type="application/json", cookie=None):
            data = (body.encode() if isinstance(body, str)
                    else json.dumps(body, ensure_ascii=False).encode())
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            if cookie is not None:
                self.send_header("Set-Cookie", cookie)
            if content_type.startswith("text/html"):
                self.send_header("Content-Security-Policy", HTML_HEADERS["Content-Security-Policy"])
                self.send_header("Referrer-Policy", HTML_HEADERS["Referrer-Policy"])
            else:
                self.send_header("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(data)

        def actor(self, *, key_only=False):
            # HF may need the Authorization header for its own private Space
            # credentials. A bad session must never fall back to another key.
            self.session_key = None
            if "X-Matrix-Session" not in self.headers:
                return identities.authenticate(self.headers.get("Authorization"),
                                               self.headers.get("X-Matrix-Token"))
            if key_only:
                raise Rejected(403, "an access key is required")
            if "X-Matrix-Token" in self.headers or len(self.headers.get_all("X-Matrix-Session")) != 1:
                raise Rejected(401, "authentication required")
            self.session_key = sessions.digest(self.headers["X-Matrix-Session"])
            actor = sessions.resolve(self.session_key, activity=self.headers.get("X-Matrix-Activity") == "1")
            if not actor:
                raise Rejected(401, "sign in again")
            return actor

        # Hugging Face shows a Space inside its own page, so the cookie has to work in a frame.
        # Partitioned ties it to that page. It is never accepted in place of a login or a key.
        COOKIE = "__Host-matrix_device"

        def device_cookie(self, value, seconds=None):
            age = "" if seconds is None else f" Max-Age={seconds};"
            return f"{self.COOKIE}={value}; Path=/;{age} Secure; HttpOnly; SameSite=None; Partitioned"

        def device_value(self):
            for part in self.headers.get("Cookie", "").split(";"):
                key, _, value = part.strip().partition("=")
                if key == self.COOKIE:
                    return value
            return None

        def device(self, action):
            """/api/device/...: remember this browser, open a login with it, or forget it."""
            body = self.request_body()
            if action == "remember":
                fields(body, {"keep"})
                if not isinstance(body["keep"], bool):
                    raise Rejected(400, "keep must be true or false")
                name, _role = self.actor()
                value = devices.add(name, body["keep"])
                sessions.extend(self.session_key)
                return self.reply({"ok": True}, cookie=self.device_cookie(
                    value, devices.seconds(True)[1] if body["keep"] else None))
            fields(body, {"everywhere"} if action == "forget" else set())
            if action == "open":
                name = devices.open(self.device_value())
                if name is None:
                    return self.reply({"session": None})
                return self.reply({"session": sessions.issue((name, identities.role(name)), idle=LIFETIME_SECONDS)})
            if action == "forget":
                if body["everywhere"] is True:
                    name, _role = self.actor()
                    devices.remove_person(name)
                    sessions.revoke_person(name)
                else:
                    devices.remove(self.device_value())
                return self.reply({"ok": True}, cookie=self.device_cookie("", 0))
            raise Rejected(404, "not found")

        def login(self):
            if not admin.enabled:
                raise Rejected(404, "not found")
            if "X-Matrix-Session" in self.headers or "X-Matrix-Token" in self.headers:
                raise Rejected(400, "use one sign-in method")
            body = self.request_body()
            fields(body, {"email", "password"})
            try:
                actor = admin.authenticate(body["email"], body["password"])
            except brain_auth.LoginThrottled:
                raise Rejected(429, "try again in a minute") from None
            if not actor:
                raise Rejected(401, "sign-in failed")
            return self.reply({"session": sessions.issue(actor)})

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

        def static(self, name):
            data = (STATIC / name).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", STATIC_FILES[name] + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "public, max-age=3600")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(data)

        def stream(self, session, position):
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Accel-Buffering", "no")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Position", str(max(position, session.start)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.flush()

            def write(chunk):
                if self.session_key is not None and not sessions.resolve(self.session_key):
                    raise OSError("session ended")
                self.wfile.write(chunk)
                self.wfile.flush()
            try:
                session.read(position, write)
            except OSError:
                pass  # the page went away; it reconnects or the session ends

        def terminal(self, method, parts, query):
            """/api/terminal/...: operators only."""
            name, role = self.actor()
            if role != "operator":
                raise Rejected(403, "the terminal is restricted to operators")
            if not brain_terminal.available():
                raise Rejected(404, "the terminal is switched off")
            # Saved host records belong to the operator. Live shells belong to
            # this specific login, even across concurrent tabs of the same user.
            owner = self.session_key if self.session_key is not None else name
            if parts == ["servers"] and method == "GET":
                return self.reply({"servers": workspace.servers(name), "sandbox": brain_lab.entry()})
            if method == "GET" and len(parts) == 2 and parts[1] == "stream":
                after = query.get("after", ["0"])[0]
                if not after.isdigit():
                    raise Rejected(400, "invalid position")
                session = terminals.get(owner, parts[0])
                if session.closed and int(after) >= session.start + len(session.data):
                    raise Rejected(410, "closed")
                return self.stream(session, int(after))
            if method != "POST":
                raise Rejected(404, "not found")
            body = self.request_body()
            if parts == ["identify"]:
                fields(body, {"host", "port"})
                return self.reply(brain_terminal.host_key(text(body["host"], 253).strip(), body["port"]))
            if parts == ["servers"]:
                return self.reply(workspace.add_server(name, body))
            if len(parts) == 3 and parts[0] == "servers" and parts[2] == "remove":
                return self.reply(workspace.remove_server(name, parts[1]))
            if parts == ["open"]:
                fields(body, {"server", "key", "password", "passphrase", "cols", "rows"})
                if not all(isinstance(body[k], str) for k in ("key", "password", "passphrase")):
                    raise Rejected(400, "invalid sign-in")
                size = terminal_size(body)
                if body["server"] == brain_lab.ID:
                    if not brain_lab.entry():
                        raise Rejected(404, "the MatrixLab sandbox is not set up")
                    session = terminals.carry(owner, lambda: brain_lab.Channel(*size))
                else:
                    server = workspace.server(name, body["server"])
                    session = terminals.open(owner, server, body["key"], body["password"], body["passphrase"], *size)
                # The login may have ended while connecting to the remote host.
                if self.session_key is not None and not sessions.resolve(self.session_key):
                    terminals.disconnect(owner)
                    raise Rejected(401, "sign in again")
                if body["server"] != brain_lab.ID:
                    workspace.used(server["id"])
                return self.reply({"id": session.id})
            if len(parts) == 2:
                session = terminals.get(owner, parts[0])
                if parts[1] == "input":
                    fields(body, {"data"})
                    if not isinstance(body["data"], str):
                        raise Rejected(400, "invalid input")
                    session.send(body["data"])
                elif parts[1] == "resize":
                    fields(body, {"cols", "rows"})
                    session.resize(*terminal_size(body))
                elif parts[1] == "close":
                    session.close()
                else:
                    raise Rejected(404, "not found")
                return self.reply({"ok": True})
            raise Rejected(404, "not found")

        def confirmed(self):
            """A login that only opened the page is not enough to show keys or change who has access."""
            if self.session_key is not None and not sessions.is_confirmed(self.session_key):
                raise Rejected(428, "confirmation required")

        def confirm(self):
            """The operator's password or access key again. It counts for ten minutes, for this login only."""
            name, role = self.actor()
            if role != "operator" or self.session_key is None:
                raise Rejected(400, "nothing to confirm")
            body = self.request_body()
            fields(body, {"secret"})
            secret = body["secret"]
            try:
                good = isinstance(secret, str) and identities.authenticate(None, secret.strip()) == (name, role)
            except Rejected:
                good = False
            if not good:
                try:
                    good = admin.confirm(name, secret)
                except brain_auth.LoginThrottled:
                    raise Rejected(429, "try again in a minute") from None
            if not good:
                raise Rejected(403, "not accepted")
            sessions.confirm(self.session_key)
            return self.reply({"ok": True})

        def manage_people(self, method, parts):
            """/api/people/...: who has access and what they may do. Operators only."""
            operator, role = self.actor()
            if role != "operator":
                raise Rejected(403, "only the operator manages access")
            if method == "GET" and not parts:
                return self.reply(people.overview())
            if method != "POST" or len(parts) not in (0, 2):
                raise Rejected(404, "not found")
            body = self.request_body()
            self.confirmed()
            if not parts:
                fields(body, {"name", "role", "permissions"})
                return self.reply(people.add(operator, body["name"], body["role"], body["permissions"]))
            name, action = parts
            if action == "update":
                fields(body, {"active", "permissions"})
                people.update(operator, name, body["active"], body["permissions"])
                if not body["active"]:
                    self.end_access(operator, name)
                elif not identities.may(name, "servers"):
                    desk.end_for(operator, name)
                return self.reply({"ok": True})
            fields(body, set())
            if action == "key":
                fresh = people.renew(operator, name)
                self.end_access(operator, name)
                return self.reply(fresh)
            if action == "remove":
                people.remove(operator, name)
                self.end_access(operator, name)
                return self.reply({"ok": True})
            raise Rejected(404, "not found")

        def end_access(self, operator, name):
            """Everything this person has open now: logins, remembered browsers and server access."""
            sessions.revoke_person(name)
            desk.end_for(operator, name)
            devices.remove_person(name)

        def access(self, method, parts):
            """/api/access/...: the operator decides about an assistant's terminal access."""
            name, role = self.actor()
            if role != "operator":
                raise Rejected(403, "only the operator decides about access")
            if not brain_terminal.available():
                raise Rejected(404, "the terminal is switched off")
            if method == "GET" and not parts:
                return self.reply(desk.overview())
            if method != "POST" or len(parts) != 2:
                raise Rejected(404, "not found")
            body = self.request_body()
            if parts[1] == "approve":
                fields(body, {"code", "server", "minutes", "key", "password", "passphrase"})
                if not all(isinstance(body[k], str) for k in ("code", "key", "password", "passphrase")) or type(body["minutes"]) is not int:
                    raise Rejected(400, "invalid approval")
                server = workspace.server(name, body["server"])
                done = desk.approve(name, label(parts[0]), body["code"], server, body["minutes"],
                                    body["key"], body["password"], body["passphrase"])
                workspace.used(server["id"])
                return self.reply(done)
            fields(body, set())
            if parts[1] in ("deny", "revoke"):
                return self.reply(getattr(desk, parts[1])(name, label(parts[0])))
            raise Rejected(404, "not found")

        def chat(self, method, parts):
            """/api/chat/...: everyone with a token, own chats only."""
            name, _role = self.actor()
            if method == "GET" and not parts:
                return self.reply({"chats": workspace.chats(name)})
            if method == "GET" and len(parts) == 1:
                return self.reply({"messages": workspace.messages(name, label(parts[0]))})
            if method == "POST" and not parts:
                body = self.request_body()
                if isinstance(body, dict) and not identities.may(name, "knowledge"):
                    body["knowledge"] = False
                return self.reply(workspace.send(name, body))
            if method == "POST" and len(parts) == 2 and parts[1] == "remove":
                self.request_body()
                return self.reply(workspace.remove_chat(name, label(parts[0])))
            raise Rejected(404, "not found")

        def pilot(self, method, parts):
            """/api/pilot/...: one approved run of the fixed hello-v1 profile. Operators only."""
            name, role = self.actor()
            if role != "operator":
                raise Rejected(403, "governed runs are restricted to operators")
            if not pilot_module.enabled():
                if method == "GET" and not parts:
                    return self.reply({"enabled": False})
                raise Rejected(404, "not found")
            try:
                pilot = pilot_module.Pilot()
                if method == "GET" and not parts:
                    return self.reply({"enabled": True, "profile": pilot.describe(),
                                       "runs": [pilot_view(r) for r in pilot.runs()],
                                       "repairs": [repair_view(r) for r in pilot.repairs()]})
                if method != "POST":
                    raise Rejected(404, "not found")
                body = self.request_body()
                if parts == ["runs"]:
                    fields(body, {"approve"})
                    if body["approve"] is not True:
                        raise Rejected(400, "approval required")
                    if not pilot_lock.acquire(blocking=False):
                        raise Rejected(409, "another run is in progress")
                    try:
                        return self.reply(pilot_view(pilot.start(name)))
                    finally:
                        pilot_lock.release()
                if len(parts) == 3 and parts[0] == "runs" and parts[2] == "review":
                    fields(body, {"accepted"})
                    if not isinstance(body["accepted"], bool):
                        raise Rejected(400, "accepted must be true or false")
                    return self.reply(pilot_view(pilot.review(label(parts[1]), reviewer=name,
                                                              accepted=body["accepted"])))
                if len(parts) == 3 and parts[0] == "repairs" and parts[2] == "decision":
                    fields(body, {"accepted", "patch_ref"})
                    if not isinstance(body["accepted"], bool):
                        raise Rejected(400, "accepted must be true or false")
                    return self.reply(repair_view(pilot.decide_repair(
                        label(parts[1]), reviewer=name, accepted=body["accepted"], patch_ref=text(body["patch_ref"], 80))))
            except pilot_module.PilotError as exc:
                raise Rejected(409, str(exc)) from exc
            except KeyError as exc:
                raise Rejected(404, "unknown run") from exc
            raise Rejected(404, "not found")

        def knowledge(self, method, parts):
            """/api/knowledge/...: everyone with a token can search, operators manage."""
            name, role = self.actor()
            if role != "operator" and parts != ["search"]:
                raise Rejected(403, "the knowledge engine is restricted to operators")
            if not identities.may(name, "knowledge"):
                raise Rejected(403, "searching documents is turned off for you")
            if method == "GET" and not parts:
                return self.reply(knowledge.overview())
            if method != "POST":
                raise Rejected(404, "not found")
            body = self.request_body()
            if parts == ["sources"]:
                fields(body, {"kind", "value"})
                return self.reply(knowledge.add(label(body["kind"]), text(body["value"], 500)))
            if parts == ["search"]:
                fields(body, {"question"})
                return self.reply({"results": knowledge.search(text(body["question"], 1000))})
            if len(parts) == 3 and parts[0] == "sources" and parts[2] in ("read", "remove"):
                return self.reply(getattr(knowledge, parts[2])(label(parts[1])))
            raise Rejected(404, "not found")

        def mcp(self, method):
            """/mcp: AI assistants, with the same tokens and roles as people."""
            if self.headers.get("Origin"):   # assistants call from a server or a program, never from a web page
                raise Rejected(403, "browser requests are not accepted here")
            actor = self.actor(key_only=True)
            if method != "POST":
                raise Rejected(405, "send messages with POST")
            people.touch(actor[0])
            message = self.request_body()
            answer = (mcp_error(None, -32600, "invalid request") if not isinstance(message, dict) else
                      mcp_respond(message, brain_connectors.tools(actor, ledger, knowledge if identities.may(actor[0], "knowledge") else None,
                                                                   desk if brain_terminal.available() and identities.may(actor[0], "servers") else None), brain_connectors.INSTRUCTIONS))
            if answer is not None:
                return self.reply(answer)
            self.send_response(202)
            self.send_header("Content-Length", "0")
            self.send_header("Connection", "close")
            self.end_headers()

        def handle_route(self, method):
            parsed = urlsplit(self.path)
            path = parsed.path
            if method == "GET" and path in ("/", "/monitor"):  # /monitor opens the Activity view
                return self.reply(index, content_type="text/html; charset=utf-8")
            if method == "GET" and path.startswith("/static/") and path[8:] in STATIC_FILES:
                return self.static(path[8:])
            if path in ("/api/login", "/api/logout"):
                if method != "POST":
                    raise Rejected(405, "use POST")
                if parsed.query or self.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin":
                    raise Rejected(403, "same-origin request required")
                if path == "/api/login":
                    return self.login()
                self.actor()
                if self.session_key is None:
                    raise Rejected(400, "session required")
                fields(self.request_body(), set())
                sessions.revoke(self.session_key)
                return self.reply({"ok": True})
            if path.startswith("/api/device/"):
                if method != "POST":
                    raise Rejected(405, "use POST")
                if parsed.query or self.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin":
                    raise Rejected(403, "same-origin request required")
                return self.device(path[12:])
            if path.startswith("/api/terminal/"):
                return self.terminal(method, path.split("/")[3:], parse_qs(parsed.query))
            if path == "/api/password-setup" and method == "POST":
                # Turns a new password into the settings to save.
                name, role = self.actor()
                if role != "operator":
                    raise Rejected(403, "only the operator can set up password sign-in")
                body = self.request_body()
                self.confirmed()
                fields(body, {"email", "password"})
                try:
                    settings = brain_auth.setup(name, body["email"], body["password"])
                except ValueError as exc:
                    raise Rejected(400, str(exc)) from None
                return self.reply({"settings": settings, "settings_url": brain_connectors.settings_url()})
            if path == "/api/confirm":
                if method != "POST":
                    raise Rejected(405, "use POST")
                return self.confirm()
            if path == "/api/people" or path.startswith("/api/people/"):
                return self.manage_people(method, path.split("/")[3:])
            if path == "/api/access" or path.startswith("/api/access/"):
                return self.access(method, path.split("/")[3:])
            if path == "/mcp":
                return self.mcp(method)
            if path == "/api/knowledge" or path.startswith("/api/knowledge/"):
                return self.knowledge(method, path.split("/")[3:])
            if path == "/api/chat" or path.startswith("/api/chat/"):
                return self.chat(method, path.split("/")[3:])
            if method == "GET" and path in ("/api/session", "/api/services", "/api/workflows",
                                             "/api/task-activity"):
                name, role = self.actor()
                if role != "operator" and path == "/api/session":
                    people.touch(name)
                if path == "/api/task-activity":
                    return self.reply(ledger.task_activity((name, role)))
                if path == "/api/services":
                    return self.reply(brain_systems.services())
                if path == "/api/workflows":
                    return self.reply(brain_systems.workflows())
                session = {"name": name, "role": role, "knowledge": brain_knowledge.configured() and identities.may(name, "knowledge"),
                           "chats_recorded": brain_monitor.stores_text(),
                           "terminal": role == "operator" and brain_terminal.available()}
                if session["terminal"]:
                    session["ssh_port"] = 8080 if os.getenv("SPACE_ID") else 22
                if role == "operator":  # to assign a new task
                    session["people"] = {r: identities.names(r) for r in ("engineer", "verifier")}
                return self.reply(session)
            if path in ("/api/connectors", "/api/connectors/access"):
                _name, role = self.actor()
                if role != "operator":
                    raise Rejected(403, "connectors are restricted to operators")
                if (method == "GET") != (path == "/api/connectors"):
                    raise Rejected(405, "method not allowed")
                if method == "POST":
                    fields(self.request_body(), set())
                    self.confirmed()
                    return self.reply(brain_connectors.access(identities))
                return self.reply({**brain_connectors.overview(), "assistant": next(
                    (p for p in people.overview()["people"] if p["name"] == brain_connectors.assistant(identities)), None)})
            if method == "GET" and path == "/api/settings":
                actor = self.actor()
                if actor[1] != "operator":
                    raise Rejected(403, "settings are restricted to operators")

                def database_works():
                    try:
                        ledger.list(actor, "")
                        return True
                    except Exception:   # whatever the driver raises, the page shows it as a problem
                        return False
                return self.reply(brain_settings.overview(database_works))
            if method == "GET" and path == "/api/monitor":
                # Project-wide telemetry: operators only.
                _name, role = self.actor()
                if role != "operator":
                    raise Rejected(403, "monitor is restricted to operators")
                return self.reply(brain_monitor.snapshot())
            if path == "/api/pilot" or path.startswith("/api/pilot/"):
                return self.pilot(method, path.split("/")[3:])
            if method == "GET" and path == "/api/health":
                return self.reply({"service": "matrix-os-brain", "status":
                                   "ready" if identities.entries else "locked",
                                   "execution_enabled": pilot_module.enabled()})
            # Explicit route allowlist. Do not mount Matrix OS's local /api/run.
            if path == "/v1/tasks" or path.startswith("/v1/tasks/"):
                actor = self.actor()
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
            except (brain_terminal.TerminalError, brain_knowledge.KnowledgeError, brain_people.PeopleError) as exc:
                self.reply({"error": str(exc), "message": str(exc)}, exc.status)
            except brain_chat.ChatError as exc:
                self.reply({"error": str(exc), "message": str(exc)}, 502)
            except (ValueError, UnicodeError, TimeoutError):
                self.reply({"error": "invalid request"}, 400)
            except sqlite3.Error:
                self.reply({"error": "ledger unavailable"}, 503)

        def do_GET(self):
            self.dispatch("GET")

        def do_POST(self):
            self.dispatch("POST")

    return Gateway((host, port), Handler)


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
