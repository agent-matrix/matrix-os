import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from matrix_os import brain_systems as systems
from tests.test_brain_server import BrainTest


class JudgeTest(unittest.TestCase):
    def test_states(self):
        ok = json.dumps({"status": "ok", "db": "ok"}).encode()
        for args, state in (
            (("page", 200, b"<html>", 100), "ok"),
            (("page", 200, b"<html>", 9000), "slow"),
            (("page", 500, b"", 100), "down"),
            (("page", 0, b"", 100), "down"),
            (("page", 403, b"", 100), "unknown"),   # a refused check is not an outage
            (("page", 429, b"", 100), "unknown"),
            (("page", 302, b"", 100), "down"),
            (("health", 200, ok, 100), "ok"),
            (("health", 200, b'{"ok":true}', 100), "ok"),
            (("health", 200, b'{"ok":false}', 100), "down"),
            (("health", 200, b'{"status":"ok","db":"down"}', 100), "down"),
            (("health", 200, b"<html>", 100), "down"),
            (("health", 200, b"[]", 100), "down"),
            (("search", 200, b'{"items":[{}]}', 100), "ok"),
            (("search", 200, b'{"items":[]}', 100), "down"),
        ):
            self.assertEqual(systems.judge(*args)[0], state, args)

    def test_only_fixed_https_addresses(self):
        for entry in systems.SERVICES:
            self.assertTrue(entry[3].startswith("https://") and entry[4].startswith("https://"))


class WorkflowTest(unittest.TestCase):
    ENTRY = systems.WORKFLOWS[0]

    def check(self, runs, status=200):
        with patch.object(systems, "_get", return_value=(status, json.dumps({"workflow_runs": runs}).encode(), 5)):
            return systems.check_workflow(self.ENTRY)

    def test_skipped_runs_do_not_hide_the_real_result(self):
        r = self.check([{"status": "completed", "conclusion": "skipped"},
                        {"status": "completed", "conclusion": "failure", "run_started_at": "2026-12-25T16:40:11Z",
                         "html_url": "https://github.com/agent-matrix/matrix-hub/actions/runs/1"}])
        self.assertEqual((r["state"], r["at"]), ("down", "2026-12-25T16:40:11Z"))
        self.assertTrue(r["run_url"].endswith("/runs/1"))

    def test_other_results(self):
        self.assertEqual(self.check([{"status": "completed", "conclusion": "success"}])["state"], "ok")
        self.assertEqual(self.check([{"status": "in_progress", "conclusion": None}])["state"], "running")
        self.assertEqual(self.check([])["detail"], "Never run")
        self.assertEqual(self.check([], status=403)["state"], "unknown")
        self.assertIsNone(self.check([{"status": "completed", "conclusion": "success",
                                       "html_url": "javascript:alert(1)"}])["run_url"])


class HttpTest(unittest.TestCase):
    def test_redirects_are_not_followed_and_no_credential_is_sent(self):
        seen = []

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                seen.append((self.path, dict(self.headers)))
                self.send_response(302)
                self.send_header("Location", "/elsewhere")
                self.send_header("Content-Length", "0")
                self.end_headers()

        srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.assertEqual(systems._get(f"http://127.0.0.1:{srv.server_address[1]}/")[0], 302)
        self.assertEqual([p for p, _ in seen], ["/"])
        self.assertFalse({"authorization", "x-matrix-token", "cookie"} & {k.lower() for k in seen[0][1]})


class EndpointTest(unittest.TestCase):
    setUp = BrainTest.setUp
    tearDown = BrainTest.tearDown
    call = BrainTest.call

    def test_every_new_endpoint_needs_a_token(self):
        with patch.object(systems, "_get", side_effect=AssertionError("must not be checked")):
            for path in ("/api/session", "/api/services", "/api/workflows"):
                self.assertEqual(self.call(path)[0], 401)
                self.assertEqual(self.call(path, "wrong")[0], 401)

    def test_session_lists_people_for_the_operator_only(self):
        code, me = self.call("/api/session", "owner")
        self.assertEqual((code, me["role"]), (200, "operator"))
        self.assertEqual(me["people"], {"engineer": ["claude-code"], "verifier": ["dot", "other"]})
        self.assertEqual(self.call("/api/session", "dot")[1], {"name": "dot", "role": "verifier", "terminal": False, "knowledge": False, "chats_recorded": False})

    def test_results_are_shared_between_viewers(self):
        systems.reset_cache()
        self.addCleanup(systems.reset_cache)
        with patch.object(systems, "_get", return_value=(200, b'{"status":"ok","items":[1]}', 9)) as got:
            first = self.call("/api/services", "owner")[1]
            self.assertEqual(first, self.call("/api/services", "dot")[1])
            self.assertEqual(got.call_count, len(systems.SERVICES))
        self.assertTrue(all(i["state"] == "ok" for i in first["items"]))
