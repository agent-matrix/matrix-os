"""Terminal access for an assistant, approved by the operator for a limited time.

1. An engineer's assistant asks through /mcp and gets a short code.
2. The operator signs in to the dashboard, sees who asks and why, types that code,
   chooses a server and a time limit, and signs in to the server with its own key.
3. The assistant runs single commands until the time ends or the operator revokes it.

The assistant never receives a key, a password, a server address or an open shell.
The code shows that the request on the page is the one in front of the operator.
Requests and connections live in memory, so a restart ends them. The log of requests,
decisions and commands is kept in the ledger database. Output is never logged.
"""
from __future__ import annotations

import secrets
import socket
import threading
import time
from dataclasses import dataclass, field

from .brain_terminal import TerminalError, sign_in

try:
    import paramiko
except ImportError:
    paramiko = None

REQUEST_SECONDS = 600
MINUTES = (15, 30, 60)
TRIES = 5
MAX_COMMAND = 2000
MAX_OUTPUT = 20_000
COMMAND_SECONDS = 60
LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"   # none that look alike

SCHEMA = """
                CREATE TABLE IF NOT EXISTS access_log (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT, access_id TEXT NOT NULL,
                    assistant TEXT NOT NULL, operator TEXT NOT NULL DEFAULT '',
                    server TEXT NOT NULL DEFAULT '', kind TEXT NOT NULL,
                    detail TEXT NOT NULL DEFAULT '', result TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
"""


@dataclass
class Access:
    id: str
    assistant: str
    reason: str
    code: str
    ends: float
    status: str = "waiting"          # waiting, open, denied, revoked, expired, closed
    tries: int = 0
    operator: str = ""
    server: str = ""
    transport: object = None
    running: threading.Lock = field(default_factory=threading.Lock)


class AccessDesk:
    def __init__(self, connection, clock=time.monotonic):
        self.connection, self.clock = connection, clock
        self.lock = threading.Lock()
        self.items: dict[str, Access] = {}

    def _log(self, item, kind, detail="", result=""):
        with self.connection() as db:
            db.execute("INSERT INTO access_log(access_id,assistant,operator,server,kind,detail,result) VALUES(?,?,?,?,?,?,?)",
                       (item.id, item.assistant, item.operator, item.server, kind, detail, result))

    def _end(self, item, status, kind):
        """Close once, whoever comes first: the operator, the time limit or a lost connection."""
        with self.lock:
            if item.status not in ("waiting", "open"):
                return False
            item.status, transport, item.transport = status, item.transport, None
        if transport is not None:
            threading.Thread(target=transport.close, daemon=True).start()   # network teardown can block
        self._log(item, kind)
        return True

    def _sweep(self):
        for item in list(self.items.values()):
            if item.status in ("waiting", "open") and self.clock() >= item.ends:
                self._end(item, "expired", "expired")
            elif item.status == "open" and not item.transport.is_active():
                self._end(item, "closed", "connection lost")
        with self.lock:
            for key in [k for k, i in self.items.items() if self.clock() > i.ends + 3600]:
                del self.items[key]

    # the assistant's side, through /mcp
    def request(self, assistant, reason):
        if not isinstance(reason, str) or not 10 <= len(reason.strip()) <= 500:
            raise TerminalError("Give the reason in 10 to 500 characters. The user reads it before deciding.")
        self._sweep()
        with self.lock:
            if any(i.assistant == assistant and i.status in ("waiting", "open") for i in self.items.values()):
                raise TerminalError("You already have a request or open access. Use terminal_status.", 409)
            code = "".join(secrets.choice(LETTERS) for _ in range(6))
            item = Access("acc_" + secrets.token_hex(8), assistant, reason.strip(), code, self.clock() + REQUEST_SECONDS)
            self.items[item.id] = item
        self._log(item, "requested", item.reason)
        return item

    def _mine(self, assistant, access_id):
        self._sweep()
        item = self.items.get(access_id)
        if item is None or item.assistant != assistant:
            raise TerminalError("There is no such access. Ask for it with terminal_request.", 404)
        return item

    def status(self, assistant, access_id):
        item = self._mine(assistant, access_id)
        return {"status": item.status, "server": item.server or None,
                "seconds_left": max(0, int(item.ends - self.clock())) if item.status in ("waiting", "open") else 0}

    def run(self, assistant, access_id, command, seconds=COMMAND_SECONDS):
        item = self._mine(assistant, access_id)
        if not isinstance(command, str) or not command.strip() or len(command) > MAX_COMMAND or "\0" in command:
            raise TerminalError(f"command must be 1 to {MAX_COMMAND} characters")
        if type(seconds) is not int or not 1 <= seconds <= COMMAND_SECONDS:
            raise TerminalError(f"seconds must be 1 to {COMMAND_SECONDS}")
        if item.status != "open":
            raise TerminalError({"waiting": "The user has not approved this yet.", "denied": "The user said no.",
                                 "revoked": "The user ended this access.", "expired": "The time is over."}.get(
                                     item.status, "The connection has ended."), 403)
        if not item.running.acquire(blocking=False):
            raise TerminalError("Another command is still running.", 409)
        try:
            with self.lock:
                transport = item.transport
            if item.status != "open" or transport is None:
                raise TerminalError("This access has ended.", 403)
            self._log(item, "command", command)   # before it runs: an unlogged command never happens
            return self._execute(transport, command, min(seconds, max(1, item.ends - self.clock())))
        finally:
            item.running.release()

    @staticmethod
    def _execute(transport, command, seconds):
        end, out, cut, channel = time.monotonic() + seconds, bytearray(), False, None
        try:
            channel = transport.open_session(timeout=10)
            channel.set_combine_stderr(True)
            channel.exec_command(command)
            channel.shutdown_write()          # nothing can be typed: a prompt ends instead of waiting
            channel.settimeout(1)
            while True:
                if time.monotonic() >= end:
                    return {"exit_code": None, "timed_out": True, "output": out.decode("utf-8", "replace"), "shortened": cut}
                try:
                    chunk = channel.recv(32_768)
                except socket.timeout:
                    continue
                if not chunk:
                    break
                out += chunk
                if len(out) > MAX_OUTPUT:     # keep the end, where errors are
                    del out[:-MAX_OUTPUT]
                    cut = True
            code = channel.recv_exit_status() if channel.status_event.wait(5) else None
            return {"exit_code": code, "timed_out": False, "output": out.decode("utf-8", "replace"), "shortened": cut}
        except (OSError, EOFError, paramiko.SSHException):
            raise TerminalError("The connection to the server ended.", 502) from None
        finally:
            if channel is not None:
                channel.close()

    # the operator's side, in the dashboard
    def overview(self):
        self._sweep()
        with self.connection() as db:
            rows = db.execute("SELECT seq,access_id,assistant,operator,server,kind,detail,created_at FROM access_log "
                              "ORDER BY seq DESC LIMIT 50").fetchall()
        log = [{k: r[k] for k in ("seq", "access_id", "assistant", "operator", "server", "kind", "detail", "created_at")} for r in rows]
        live = [{"id": i.id, "assistant": i.assistant, "reason": i.reason, "status": i.status, "server": i.server,
                 "operator": i.operator, "seconds_left": max(0, int(i.ends - self.clock()))}
                for i in self.items.values() if i.status in ("waiting", "open")]
        return {"items": live, "log": log, "minutes": list(MINUTES)}

    def _waiting(self, access_id):
        self._sweep()
        item = self.items.get(access_id)
        if item is None or item.status != "waiting":
            raise TerminalError("This request has ended.", 410)
        return item

    def approve(self, operator, access_id, code, server, minutes, key="", password="", passphrase=""):
        item = self._waiting(access_id)
        if minutes not in MINUTES:
            raise TerminalError("Choose 15, 30 or 60 minutes.")
        if not secrets.compare_digest(code.strip().upper().replace("-", "").encode(), item.code.encode()):
            item.tries += 1
            if item.tries >= TRIES:
                self._end(item, "denied", "denied: wrong code")
                raise TerminalError("Too many wrong codes. This request is closed.", 410)
            raise TerminalError("That is not the code the assistant shows. If it shows none, choose Deny.")
        transport = sign_in(server, key, password, passphrase)
        with self.lock:
            ok = item.status == "waiting"
            if ok:
                item.status, item.transport, item.operator, item.server = "open", transport, operator, server["name"]
                item.ends = self.clock() + minutes * 60
        if not ok:
            transport.close()
            raise TerminalError("This request has ended.", 410)
        self._log(item, "approved", f"{minutes} minutes")
        timer = threading.Timer(minutes * 60 + 1, self._sweep)   # closes even when nobody is looking
        timer.daemon = True
        timer.start()
        return {"ok": True}

    def deny(self, operator, access_id):
        item = self._waiting(access_id)
        item.operator = operator
        return {"ok": self._end(item, "denied", "denied")}

    def end_for(self, operator, assistant):
        """When the operator takes the permission away, whatever is waiting or open ends too."""
        for item in list(self.items.values()):
            if item.assistant == assistant and item.status in ("waiting", "open"):
                item.operator = operator
                self._end(item, "revoked", "revoked")

    def revoke(self, operator, access_id):
        item = self.items.get(access_id)
        if item is None or item.status != "open":
            raise TerminalError("This access has ended already.", 410)
        item.operator = operator
        return {"ok": self._end(item, "revoked", "revoked")}
