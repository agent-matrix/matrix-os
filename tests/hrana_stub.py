"""Loopback stand-in for Turso's Hrana-over-HTTP v2 pipeline endpoint.

Backed by a real SQLite file. Each baton is one stream with its own sqlite3
connection, so BEGIN ... COMMIT across requests behaves like a server-side
transaction. Only what matrix_os.libsql_http sends is implemented. Tests only.
"""
import base64
import itertools
import json
import sqlite3
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def _cell(v):
    if v is None:
        return {"type": "null"}
    if isinstance(v, int):
        return {"type": "integer", "value": str(v)}
    if isinstance(v, float):
        return {"type": "float", "value": v}
    if isinstance(v, bytes):
        return {"type": "blob", "base64": base64.b64encode(v).decode()}
    return {"type": "text", "value": v}


def _arg(a):
    t = a["type"]
    return None if t == "null" else int(a["value"]) if t == "integer" else (
        float(a["value"]) if t == "float" else base64.b64decode(a["base64"]) if t == "blob" else a["value"])


class HranaStub:
    def __init__(self, path, token):
        self.path, self.token = str(path), token
        self.streams, self.lock, self.ids = {}, threading.Lock(), itertools.count(1)
        self.requests = 0
        self.truncate = False   # answer with half of the promised body
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                stub.requests += 1
                if self.path != "/v2/pipeline":
                    return self._send(404, {"error": "not found"})
                if self.headers.get("Authorization") != "Bearer " + stub.token:
                    return self._send(401, {"error": "unauthorized"})
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                self._send(200, stub.pipeline(body))

            def _send(self, code, obj):
                data = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data[:len(data) // 2] if stub.truncate else data)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = "http://127.0.0.1:%d" % self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        for db in self.streams.values():
            db.close()

    def pipeline(self, body):
        baton = body.get("baton")
        with self.lock:
            db = self.streams.pop(baton, None) if baton else None
        if db is None:
            db = sqlite3.connect(self.path, timeout=5, isolation_level=None, check_same_thread=False)
        results, closed = [], False
        for req in body["requests"]:
            try:
                if req["type"] == "execute":
                    st = req["stmt"]
                    cur = db.execute(st["sql"], [_arg(a) for a in st.get("args", [])])
                    cols = [d[0] for d in (cur.description or [])]
                    rows = [[_cell(v) for v in r] for r in cur.fetchall()] if cols else []
                    results.append({"type": "ok", "response": {"type": "execute", "result": {
                        "cols": [{"name": c} for c in cols], "rows": rows,
                        "affected_row_count": max(cur.rowcount, 0),
                        "last_insert_rowid": str(cur.lastrowid) if cur.lastrowid else None}}})
                elif req["type"] == "sequence":
                    db.executescript(req["sql"])
                    results.append({"type": "ok", "response": {"type": "sequence"}})
                elif req["type"] == "close":
                    closed = True
                    results.append({"type": "ok", "response": {"type": "close"}})
            except sqlite3.Error as exc:
                results.append({"type": "error", "error": {"message": str(exc), "code": "SQLITE_ERROR"}})
        if closed:
            db.close()
            return {"baton": None, "base_url": None, "results": results}
        new = "b%d" % next(self.ids)
        with self.lock:
            self.streams[new] = db
        return {"baton": new, "base_url": None, "results": results}
