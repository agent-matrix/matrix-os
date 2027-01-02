import json
import os
import re
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from matrix_os.brain_server import Identities, Ledger, make_server

# Synthetic credentials used only against loopback; never use in deployment.
TOKENS = {"owner": "o"*40, "claude-code": "e"*40, "dot": "q"*40, "other": "x"*40}
ROLES = {"owner": "operator", "claude-code": "engineer", "dot": "verifier", "other": "verifier"}
SPEC = json.dumps({n:{"role":ROLES[n], "token":t} for n,t in TOKENS.items()})
CREATE = {"id":"task-1","event_id":"create-1","goal":"verify the local fixture",
          "target":"example/repo","engineer":"claude-code","verifier":"dot"}
IMPLEMENT = {"event_id":"impl-1","commit":"a"*40,"summary":"local candidate"}
VERIFY = {"event_id":"qa-1","commit":"a"*40,"implementation_event":"impl-1",
          "outcome":"PASS","summary":"local fixture passed"}


class BrainTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "brain.sqlite3"
        self.ids = Identities(SPEC)
        self.ledger = Ledger(self.path, self.ids)
        self.server = make_server(self.ids, self.ledger, port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = "http://127.0.0.1:" + str(self.server.server_address[1])

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.temp.cleanup()

    def call(self, path, actor=None, payload=None):
        headers = {}
        if actor is not None:
            headers["Authorization"] = "Bearer " + TOKENS.get(actor, actor)
        data = None
        if payload is not None:
            data = json.dumps(payload).encode()
            headers["Content-Type"] = "application/json"
        request = Request(self.url+path, data=data, headers=headers)
        try:
            response = urlopen(request, timeout=3)
        except HTTPError as exc:
            response = exc
        with response:
            return response.status, json.loads(response.read())

    def create(self):
        return self.call("/v1/tasks","owner",CREATE)

    def test_locked_and_distinct_keys(self):
        self.assertEqual(Identities().entries, {})
        with self.assertRaises(ValueError):
            Identities(json.dumps({"a":{"role":"operator","token":"a"*40},
                                  "b":{"role":"engineer","token":"a"*40}}))

    def test_health_does_not_expose_tasks_or_identities(self):
        code, result = self.call("/api/health")
        self.assertEqual(code, 200)
        self.assertFalse(result["execution_enabled"])
        self.assertNotIn("owner",json.dumps(result))

    def test_no_execution_or_approval_endpoint(self):
        self.assertEqual(self.call("/api/run","owner",{"goal":"deploy","approve":True})[0],404)
        self.assertEqual(self.call("/v1/tasks","owner",{**CREATE,"approve":True})[0],400)

    def test_authentication(self):
        self.assertEqual(self.call("/v1/tasks")[0],401)
        self.assertEqual(self.call("/v1/tasks","bad")[0],401)

    def test_only_operator_creates(self):
        self.assertEqual(self.call("/v1/tasks","claude-code",CREATE)[0],403)
        self.assertEqual(self.create()[0],200)

    def test_distinct_roles(self):
        self.assertEqual(self.call("/v1/tasks","owner",
                                   {**CREATE,"verifier":"claude-code"})[0],400)

    def test_happy_path_and_persistence(self):
        self.assertEqual(self.create()[0],200)
        self.assertEqual(self.call("/v1/tasks/task-1/implementation","claude-code",IMPLEMENT)[1]["status"],"awaiting_qa")
        self.assertEqual(self.call("/v1/tasks/task-1/verification","dot",VERIFY)[1]["status"],"qa_passed")
        reopened = Ledger(self.path,self.ids)
        data = reopened.read(("owner","operator"),"task-1")
        self.assertEqual(data["status"],"qa_passed")
        self.assertEqual(len(data["events"]),3)
        self.assertEqual(data["evidence_trust"],"participant-reported")

    def test_participant_visibility(self):
        self.create()
        self.assertEqual(self.call("/v1/tasks/task-1","other")[0],404)
        self.assertEqual(self.call("/v1/tasks","other")[1]["tasks"],[])
        self.assertEqual(len(self.call("/v1/tasks","dot")[1]["tasks"]),1)

    def test_task_activity_is_read_only_and_participant_scoped(self):
        path = "/api/task-activity"
        self.assertEqual(self.create()[0], 200)
        self.assertEqual(self.call("/v1/tasks/task-1/implementation", "claude-code", IMPLEMENT)[0], 200)
        self.assertEqual(self.call(path)[0], 401)
        self.assertEqual(self.call(path, "owner", {})[0], 404)
        self.assertEqual(self.call(path, "other"), (200, {"items": []}))
        history = self.call("/v1/tasks/task-1", "owner")[1]["events"]
        expected = [{"task_id": CREATE["id"], "target": CREATE["target"],
                     "actor": event["actor"], "kind": event["kind"], "status": event["status"],
                     "created_at": event["created_at"]} for event in reversed(history)]
        for participant in ("owner", "claude-code", "dot"):
            self.assertEqual(self.call(path, participant), (200, {"items": expected}))

    def test_task_activity_limits_after_visibility_filter(self):
        for i in range(14):
            task = {**CREATE, "id": f"task-{i}", "event_id": f"create-{i}",
                    "verifier": "other" if i == 13 else "dot"}
            self.assertEqual(self.call("/v1/tasks", "owner", task)[0], 200)
        code, result = self.call("/api/task-activity", "dot")
        self.assertEqual(code, 200)
        self.assertEqual([item["task_id"] for item in result["items"]],
                         [f"task-{i}" for i in range(12, 0, -1)])

    def test_engineer_cannot_verify_self(self):
        self.create()
        self.call("/v1/tasks/task-1/implementation","claude-code",IMPLEMENT)
        self.assertEqual(self.call("/v1/tasks/task-1/verification","claude-code",VERIFY)[0],403)
        self.assertEqual(self.call("/v1/tasks/task-1/verification","other",VERIFY)[0],404)

    def test_wrong_commit_and_stale_verification(self):
        self.create()
        self.call("/v1/tasks/task-1/implementation","claude-code",IMPLEMENT)
        self.assertEqual(self.call("/v1/tasks/task-1/verification","dot",{**VERIFY,"commit":"b"*40})[0],409)
        self.assertEqual(self.call("/v1/tasks/task-1/verification","dot",{**VERIFY,"outcome":"FAIL"})[1]["status"],"needs_repair")
        self.call("/v1/tasks/task-1/implementation","claude-code",{**IMPLEMENT,"event_id":"impl-2","commit":"b"*40})
        self.assertEqual(self.call("/v1/tasks/task-1/verification","dot",{**VERIFY,"event_id":"qa-2"})[0],409)
        self.assertEqual(self.call("/v1/tasks/task-1/verification","dot",{**VERIFY,"event_id":"qa-3","commit":"b"*40,"implementation_event":"impl-2"})[1]["status"],"qa_passed")

    def test_idempotent_event_and_conflict(self):
        self.create()
        self.assertTrue(self.create()[1]["duplicate"])
        self.call("/v1/tasks/task-1/implementation","claude-code",IMPLEMENT)
        self.assertTrue(self.call("/v1/tasks/task-1/implementation","claude-code",IMPLEMENT)[1]["duplicate"])
        self.assertEqual(self.call("/v1/tasks/task-1/implementation","claude-code",{**IMPLEMENT,"summary":"different"})[0],409)
        self.assertEqual(len(self.call("/v1/tasks/task-1","owner")[1]["events"]),2)

    def test_blocked_and_cancel(self):
        self.create()
        self.call("/v1/tasks/task-1/implementation","claude-code",IMPLEMENT)
        self.assertEqual(self.call("/v1/tasks/task-1/verification","dot",{**VERIFY,"outcome":"BLOCKED"})[1]["status"],"qa_blocked")
        self.assertEqual(self.call("/v1/tasks/task-1/cancel","dot",{"event_id":"c","summary":"stop"})[0],403)
        self.assertEqual(self.call("/v1/tasks/task-1/cancel","owner",{"event_id":"c","summary":"stop"})[1]["status"],"cancelled")

    def test_invalid_commit(self):
        self.create()
        self.assertEqual(self.call("/v1/tasks/task-1/implementation","claude-code",{**IMPLEMENT,"commit":"abc123"})[0],400)


# Private HF Spaces use `Authorization` for the caller's HF token, so the
# gateway token can travel in `X-Matrix-Token` instead.
def _raw(self, path, headers):
    try:
        return urlopen(Request(self.url + path, headers=headers), timeout=3).status
    except HTTPError as exc:
        return exc.code


def _test_x_matrix_token_authenticates_alongside_a_foreign_bearer(self):
    headers = {"Authorization": "Bearer hf_platform_token_not_for_the_gateway",
               "X-Matrix-Token": TOKENS["owner"]}
    self.assertEqual(_raw(self, "/v1/tasks", headers), 200)


def _test_bad_x_matrix_token_is_rejected_even_with_a_valid_bearer(self):
    headers = {"Authorization": "Bearer " + TOKENS["owner"], "X-Matrix-Token": "wrong"}
    self.assertEqual(_raw(self, "/v1/tasks", headers), 401)


def _test_empty_x_matrix_token_is_rejected(self):
    self.assertEqual(_raw(self, "/v1/tasks", {"X-Matrix-Token": ""}), 401)


def _test_bearer_alone_still_works(self):
    self.assertEqual(_raw(self, "/v1/tasks", {"Authorization": "Bearer " + TOKENS["owner"]}), 200)


for _t in (_test_x_matrix_token_authenticates_alongside_a_foreign_bearer,
           _test_bad_x_matrix_token_is_rejected_even_with_a_valid_bearer,
           _test_empty_x_matrix_token_is_rejected, _test_bearer_alone_still_works):
    setattr(BrainTest, _t.__name__[1:], _t)
del _t




try:  # pytest (package import) and `unittest discover -s tests` (top level)
    from tests.hrana_stub import HranaStub  # noqa: E402
except ImportError:  # pragma: no cover
    from hrana_stub import HranaStub  # noqa: E402
from matrix_os import libsql_http  # noqa: E402


class BrainTursoTest(BrainTest):
    """Every BrainTest case again, with the ledger stored through the libSQL
    (Turso) HTTP client against a loopback Hrana stub."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "remote.sqlite3"
        self.stub = HranaStub(self.path, "t" * 40)
        self.ids = Identities(SPEC)
        self.ledger = Ledger(self.path, self.ids, remote=(self.stub.url, "t" * 40))
        self.server = make_server(self.ids, self.ledger, port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = "http://127.0.0.1:" + str(self.server.server_address[1])

    def tearDown(self):
        super().tearDown()
        self.stub.stop()

    def test_turso_wrong_token_fails_closed(self):
        ledger = Ledger(self.path, self.ids, remote=(self.stub.url, "wrong" * 8))
        with self.assertRaises(libsql_http.LibsqlError):
            ledger.list(("owner", "operator"))

    def test_turso_unreachable_answers_503_not_crash(self):
        dead = Ledger(self.path, self.ids, remote=("http://127.0.0.1:9", "t" * 40))
        server = make_server(self.ids, dead, port=0)
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            url = "http://127.0.0.1:%d/v1/tasks" % server.server_address[1]
            req = Request(url, headers={"X-Matrix-Token": TOKENS["owner"]})
            with self.assertRaises(HTTPError) as ctx:
                urlopen(req, timeout=5)
            self.assertEqual(ctx.exception.code, 503)
        finally:
            server.shutdown()
            server.server_close()

    def test_turso_data_survives_a_new_ledger_instance(self):
        self.call("/v1/tasks", "owner", CREATE)
        again = Ledger(self.path, self.ids, remote=(self.stub.url, "t" * 40))
        self.assertEqual([t["id"] for t in again.list(("owner", "operator"))["tasks"]], ["task-1"])


class TruncatedAnswerTest(unittest.TestCase):
    """A Turso answer cut off mid-body is an outage (503), not a crash."""

    def test_startup_and_requests_survive(self):
        with tempfile.TemporaryDirectory() as tmp:
            stub = HranaStub(Path(tmp) / "r.sqlite3", "t" * 40)
            self.addCleanup(stub.stop)
            stub.truncate = True
            ledger = Ledger(Path(tmp) / "x", Identities(SPEC), (stub.url, "t" * 40))
            with self.assertRaises(sqlite3.Error):
                ledger.list(("owner", "operator"))
            stub.truncate = False
            self.assertEqual(ledger.list(("owner", "operator"))["tasks"], [])


class LibsqlHttpUnitTest(unittest.TestCase):
    def test_url_schemes(self):
        self.assertEqual(libsql_http.http_url("libsql://db-org.aws-us-east-1.turso.io"),
                         "https://db-org.aws-us-east-1.turso.io")
        self.assertEqual(libsql_http.http_url("http://127.0.0.1:8080/"), "http://127.0.0.1:8080")
        with self.assertRaises(ValueError):
            libsql_http.http_url("ftp://x")

    def test_token_required(self):
        with self.assertRaises(ValueError):
            libsql_http.Connection("libsql://x.turso.io", "")




class BrainUiTest(unittest.TestCase):
    """The Space page: self-contained, locked down, no secrets or task data."""

    setUp = BrainTest.setUp
    tearDown = BrainTest.tearDown

    def test_no_function_replaces_another(self):
        """Two functions with one name in the page: the second silently wins, and a button stops working."""
        with urlopen(self.url + "/", timeout=3) as resp:
            names = re.findall(r"^  function (\w+)", resp.read().decode(), re.M)
        self.assertGreater(len(names), 40)
        self.assertEqual(sorted({n for n in names if names.count(n) > 1}), [])

    def test_index_is_self_contained_and_locked_down(self):
        with urlopen(self.url + "/", timeout=3) as resp:
            html = resp.read().decode()
            csp = resp.headers["Content-Security-Policy"]
            self.assertTrue(resp.headers["Content-Type"].startswith("text/html"))
            self.assertEqual(resp.headers["Referrer-Policy"], "no-referrer")
        self.assertIn("connect-src 'self'", csp)
        self.assertIn("frame-ancestors 'self' https://huggingface.co", csp)
        self.assertNotIn("http://", html.replace("http://www.w3.org", ""))  # no external assets
        self.assertNotIn("https://", html)
        self.assertNotIn("localStorage", html)
        self.assertNotIn("sessionStorage", html)
        self.assertNotIn("innerHTML", html)  # ledger values are inserted as text
        self.assertIn("X-Matrix-Token", html)

    def test_json_responses_keep_strict_csp(self):
        with urlopen(self.url + "/api/health", timeout=3) as resp:
            self.assertEqual(resp.headers["Content-Security-Policy"], "default-src 'none'; frame-ancestors 'none'")




class BrainMonitorTest(unittest.TestCase):
    """/monitor page and /api/monitor Langfuse summary (fake Langfuse API)."""

    setUp = BrainTest.setUp
    tearDown = BrainTest.tearDown

    ROWS = [
        {"id": "a", "traceId": "t1", "projectId": "p1", "type": "SPAN", "name": "POST /v1/chat",
         "level": "DEFAULT", "parentObservationId": None, "startTime": "2026-12-23T10:00:00.000Z",
         "endTime": "2026-12-23T10:00:02.000Z"},
        {"id": "b", "traceId": "t1", "projectId": "p1", "type": "GENERATION", "name": "llm.groq",
         "level": "ERROR", "parentObservationId": "a", "model": "groq-model",
         "startTime": "2026-12-23T10:00:00.100Z", "endTime": "2026-12-23T10:00:00.400Z"},
        {"id": "c", "traceId": "t1", "projectId": "p1", "type": "GENERATION", "name": "llm.gemini",
         "level": "DEFAULT", "parentObservationId": "a", "model": "gemini-model", "totalUsage": 120,
         "totalCost": 0.0012, "startTime": "2026-12-23T10:00:00.500Z", "endTime": "2026-12-23T10:00:01.700Z"},
    ]

    def _fake_langfuse(self, pages=None, redirect_to=None):
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        seen = {"paths": [], "auths": []}
        pages = pages or [self.ROWS]

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                seen["path"], seen["auth"] = self.path, self.headers.get("Authorization")
                seen["paths"].append(self.path)
                seen["auths"].append(self.headers.get("Authorization"))
                if redirect_to:
                    self.send_response(302)
                    self.send_header("Location", redirect_to + self.path)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                n = len(seen["paths"]) - 1
                page = pages[min(n, len(pages) - 1)]
                meta = {"cursor": f"c{n + 1}"} if n + 1 < len(pages) else {}
                body = json.dumps({"data": page, "meta": meta}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return f"http://127.0.0.1:{srv.server_address[1]}", seen

    def _get(self, path, token=None):
        headers = {"X-Matrix-Token": token} if token else {}
        try:
            with urlopen(Request(self.url + path, headers=headers), timeout=5) as r:
                return r.status, r.read().decode(), r.headers
        except HTTPError as exc:
            return exc.code, exc.read().decode(), exc.headers

    def test_monitor_page_is_served_locked_down(self):
        status, html, headers = self._get("/monitor")
        self.assertEqual(status, 200)
        self.assertIn("connect-src 'self'", headers["Content-Security-Policy"])
        self.assertIn("X-Matrix-Token", html)
        self.assertNotIn("innerHTML", html)
        self.assertNotIn("localStorage", html)

    def test_api_monitor_needs_a_token(self):
        self.assertEqual(self._get("/api/monitor")[0], 401)
        self.assertEqual(self._get("/api/monitor", "wrong")[0], 401)

    def test_api_monitor_not_configured(self):
        from unittest.mock import patch
        from matrix_os import brain_monitor
        brain_monitor.reset_cache()
        env = {k: v for k, v in os.environ.items() if not k.startswith("LANGFUSE_")}
        with patch.dict(os.environ, env, clear=True):
            status, body, _ = self._get("/api/monitor", TOKENS["owner"])
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {"configured": False})

    def test_api_monitor_summarizes_langfuse(self):
        from unittest.mock import patch
        from matrix_os import brain_monitor
        url, seen = self._fake_langfuse()
        brain_monitor.reset_cache()
        with patch.dict(os.environ, {"LANGFUSE_PUBLIC_KEY": "pk-test", "LANGFUSE_SECRET_KEY": "sk-test",
                                     "LANGFUSE_BASE_URL": url}):
            status, body, _ = self._get("/api/monitor", TOKENS["owner"])
        brain_monitor.reset_cache()
        self.assertEqual(status, 200)
        d = json.loads(body)
        self.assertEqual((d["traces"], d["observations"], d["generations"], d["errors"]), (1, 3, 2, 1))
        self.assertEqual(d["latency_ms"], {"p50": 300, "p95": 1200, "basis": "model calls"})
        self.assertEqual(d["tokens"], 120)
        self.assertEqual({m["model"] for m in d["models"]}, {"groq-model", "gemini-model"})
        self.assertEqual(d["recent"][0]["name"], "POST /v1/chat")
        self.assertEqual(d["recent"][0]["ms"], 2000)
        self.assertTrue(d["recent"][0]["url"].endswith("/project/p1/traces/t1"))
        self.assertIn("/api/public/v2/observations?", seen["path"])
        self.assertIn("fields=core%2Cbasic%2Cusage%2Cmodel", seen["path"])  # never input/output/metadata
        self.assertTrue(seen["auth"].startswith("Basic "))

    def _monitor_with(self, url, token="owner"):
        from unittest.mock import patch
        from matrix_os import brain_monitor
        brain_monitor.reset_cache()
        with patch.dict(os.environ, {"LANGFUSE_PUBLIC_KEY": "pk-test", "LANGFUSE_SECRET_KEY": "sk-test",
                                     "LANGFUSE_BASE_URL": url}):
            out = self._get("/api/monitor", TOKENS[token])
        brain_monitor.reset_cache()
        return out

    def test_monitor_is_operator_only(self):
        url, _ = self._fake_langfuse()
        for who in ("claude-code", "dot"):
            self.assertEqual(self._monitor_with(url, who)[0], 403)
        self.assertEqual(self._monitor_with(url, "owner")[0], 200)

    def test_redirect_never_carries_the_credential(self):
        other, seen_other = self._fake_langfuse()
        first, seen_first = self._fake_langfuse(redirect_to=other)
        status, body, _ = self._monitor_with(first)
        self.assertEqual(status, 200)
        self.assertIn("error", json.loads(body))
        self.assertTrue(seen_first["auths"][0].startswith("Basic "))
        self.assertEqual(seen_other["paths"], [])          # the second origin got nothing

    def test_cursor_pages_are_followed_and_capped(self):
        from matrix_os import brain_monitor
        row = dict(self.ROWS[0])
        pages = [[dict(row, id=f"r{i}", traceId=f"t{i}")] for i in range(brain_monitor.MAX_PAGES + 2)]
        url, seen = self._fake_langfuse(pages=pages)
        d = json.loads(self._monitor_with(url)[1])
        self.assertEqual(d["observations"], brain_monitor.MAX_PAGES)
        self.assertTrue(d["truncated"])
        self.assertIn("cursor=c1", seen["paths"][1])
        url2, _ = self._fake_langfuse(pages=pages[:2])
        d2 = json.loads(self._monitor_with(url2)[1])
        self.assertEqual((d2["observations"], d2["truncated"]), (2, False))

    def test_base_url_must_be_a_plain_https_origin(self):
        from unittest.mock import patch
        from matrix_os import brain_monitor
        cases = {"https://us.cloud.langfuse.com": "https://us.cloud.langfuse.com",
                 "https://us.cloud.langfuse.com/": "https://us.cloud.langfuse.com",
                 "http://evil.example": "", "https://u:p@x.example": "",
                 "https://x.example/path": "", "https://x.example?q=1": "", "ftp://x.example": ""}
        for raw, want in cases.items():
            with patch.dict(os.environ, {"LANGFUSE_BASE_URL": raw}):
                self.assertEqual(brain_monitor.base_url(), want, raw)


if __name__ == "__main__":
    unittest.main()
