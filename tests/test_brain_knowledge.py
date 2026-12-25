"""Knowledge engine against a small stand-in for Qdrant, or a real one:
TEST_QDRANT_URL=http://127.0.0.1:6333 TEST_QDRANT_KEY=... pytest tests/test_brain_knowledge.py"""
import json
import os
import re
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

try:
    from matrix_knowledge.sources import Skip
except ImportError:
    raise unittest.SkipTest("matrix-knowledge is not installed") from None

from matrix_os import brain_chat, brain_knowledge
from tests import test_brain_server as gateway


class FakeQdrant(BaseHTTPRequestHandler):
    meaning = False

    def log_message(self, *a):
        pass

    def answer(self, result, status=200):
        data = json.dumps({"result": result} if status == 200 else {"status": {"error": result}}).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def handle_any(self):
        points = self.server.collections
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"null")
        path = self.path.split("?")[0].split("/")
        if self.headers["api-key"] != "right":
            return self.answer("forbidden", 401)
        name, rest = path[2], "/".join(path[3:])
        if name not in points and not (self.command == "PUT" and not rest):
            return self.answer("missing", 404)
        if not rest:
            points.setdefault(name, {})
            return self.answer({"points_count": len(points[name])})
        if rest == "points":
            points[name].update({p["id"]: p["payload"] for p in body["points"]})
        elif rest == "points/delete":
            def matches(c, payload):
                return payload[c["key"]] == c["match"]["value"]
            must, never = body["filter"]["must"], body["filter"].get("must_not", [])
            points[name] = {k: v for k, v in points[name].items() if not all(matches(c, v) for c in must)
                            or any(matches(c, v) for c in never)}
        elif rest == "points/query":
            query = body.get("query")
            if "prefetch" in body:
                query = body["prefetch"][0]["query"]
            elif query["model"] != brain_knowledge.WORDS and not self.meaning:
                return self.answer("InferenceService URL not configured", 500)
            words = set(re.findall(r"\w+", query["text"].lower()))
            hits = [v for v in points[name].values() if words & set(re.findall(r"\w+", (v["title"] + v["text"]).lower()))]
            return self.answer({"points": [{"payload": h} for h in hits[:body["limit"]]]})
        return self.answer({"status": "completed"})
    do_GET = do_POST = do_PUT = handle_any


class KnowledgeTest(unittest.TestCase):
    call = gateway.BrainTest.call
    tearDown = gateway.BrainTest.tearDown

    def setUp(self):
        url, key = os.getenv("TEST_QDRANT_URL"), os.getenv("TEST_QDRANT_KEY", "")
        self.real = bool(url)
        if not url:
            fake = ThreadingHTTPServer(("127.0.0.1", 0), FakeQdrant)
            fake.collections = {}
            threading.Thread(target=fake.serve_forever, daemon=True).start()
            self.addCleanup(fake.server_close)
            self.addCleanup(fake.shutdown)
            url, key = f"http://127.0.0.1:{fake.server_address[1]}", "right"
        env = patch.dict(os.environ, {"QDRANT_URL": url, "QDRANT_API_KEY": key,
                                      "QDRANT_COLLECTION": f"test-{time.time_ns()}"})
        env.start()
        self.addCleanup(env.stop)
        if self.real:
            self.addCleanup(lambda: brain_knowledge.call("DELETE", brain_knowledge.collection()))
        self.rows = [("Install", "https://example.org/install", "Install Matrix CLI with pip."),
                     ("Uninstall", "https://example.org/remove", "Delete the folder to uninstall.")]
        docs = patch.object(brain_knowledge, "documents", lambda client, kind, value: iter(self.rows))
        docs.start()
        self.addCleanup(docs.stop)
        gateway.BrainTest.setUp(self)

    def add(self, value="acme/docs"):
        code, out = self.call("/api/knowledge/sources", "owner", {"kind": "github", "value": value})
        self.assertEqual(code, 200, out)
        self.wait()
        return out["id"]

    def wait(self):
        for _ in range(200):
            state = self.call("/api/knowledge", "owner")[1]
            if not any(s["status"] == "reading" for s in state["sources"]):
                return state
            time.sleep(0.02)
        self.fail("still reading")

    def search(self, question):
        return [r["url"] for r in self.call("/api/knowledge/search", "owner", {"question": question})[1]["results"]]

    def test_add_search_update_remove(self):
        source = self.add()
        state = self.wait()
        self.assertEqual((state["passages"], state["meaning"]), (2, False))
        self.assertEqual((state["sources"][0]["status"], state["sources"][0]["documents"]), ("ready", 2))
        self.assertEqual(self.search("How to install it with pip?")[0], "https://example.org/install")
        self.rows = [("Upgrade", "https://example.org/upgrade", "Upgrade using uv.")]
        self.assertEqual(self.call(f"/api/knowledge/sources/{source}/read", "owner", {})[0], 200)
        self.assertEqual(self.wait()["passages"], 1)   # pages gone from the source leave the search
        self.assertEqual(self.search("pip"), [])
        self.assertEqual(self.call(f"/api/knowledge/sources/{source}/remove", "owner", {})[0], 200)
        state = self.wait()
        self.assertEqual((state["sources"], state["passages"]), ([], 0))

    def test_unreadable_parts_keep_their_earlier_version(self):
        source = self.add()
        self.rows = [self.rows[0], ("Uninstall", self.rows[1][1], Skip("HTTP 503", keep=True))]
        self.call(f"/api/knowledge/sources/{source}/read", "owner", {})
        state = self.wait()
        self.assertEqual(state["passages"], 2)
        self.assertIn("earlier version was kept", state["sources"][0]["note"])

    def test_a_failed_read_keeps_what_was_there(self):
        source = self.add()

        def broken(*_):
            raise OSError("no network")
            yield
        with patch.object(brain_knowledge, "documents", broken):
            self.call(f"/api/knowledge/sources/{source}/read", "owner", {})
            state = self.wait()
        self.assertEqual((state["sources"][0]["status"], state["passages"]), ("failed", 2))
        self.assertIn("no network", state["sources"][0]["note"])

    def test_large_sources_are_cut(self):
        with patch.object(brain_knowledge, "MAX_PASSAGES", 1):
            self.add()
        self.assertIn("too large", self.wait()["sources"][0]["note"])

    def test_operators_only(self):
        for actor, code in ((None, 401), ("dot", 403), ("claude-code", 403)):
            self.assertEqual(self.call("/api/knowledge", actor)[0], code)
            self.assertEqual(self.call("/api/knowledge/sources", actor, {"kind": "github", "value": "a/b"})[0], code)

    def test_everyone_signed_in_can_search(self):
        self.add()
        body = {"question": "pip"}
        self.assertEqual(len(self.call("/api/knowledge/search", "claude-code", body)[1]["results"]), 1)
        self.assertEqual(self.call("/api/knowledge/search", None, body)[0], 401)

    def test_sources_are_checked(self):
        check = brain_knowledge.check_source
        self.assertEqual(check("github", "https://github.com/acme/docs.git"), "acme/docs")
        with patch("matrix_os.brain_terminal.resolve"):
            self.assertEqual(check("website", "www.example.com/a?b"), "https://www.example.com")
            self.assertEqual(check("page", "https://example.com/a#b"), "https://example.com/a")
        for kind, value in (("github", "a/.."), ("github", "a b"), ("page", "http://example.com"), ("other", "x"),
                            ("page", "https://user@example.com"), ("page", "https://example.com:8443/"),
                            ("page", "https://127.0.0.1/"), ("website", "https://169.254.169.254")):
            with self.assertRaises(brain_knowledge.KnowledgeError, msg=value):
                check(kind, value)

    def test_wrong_key_and_missing_settings(self):
        with patch.dict(os.environ, {"QDRANT_API_KEY": "wrong"}):
            self.assertIn("API key", self.call("/api/knowledge", "owner")[1]["problem"])
        with patch.dict(os.environ, {"QDRANT_API_KEY": ""}):
            self.assertFalse(self.call("/api/knowledge", "owner")[1]["configured"])
            self.assertFalse(self.call("/api/session", "owner")[1]["knowledge"])
            self.assertEqual(self.call("/api/knowledge/sources", "owner", {"kind": "github", "value": "a/b"})[0], 409)

    @unittest.skipIf(os.getenv("TEST_QDRANT_URL"), "needs the stand-in's inference service")
    def test_search_by_meaning(self):
        with patch.object(FakeQdrant, "meaning", True):
            self.add()
            self.assertTrue(self.wait()["meaning"])
            self.assertEqual(self.search("pip"), ["https://example.org/install"])

    def test_chat_uses_it_only_when_asked(self):
        self.add()
        asked = []
        with patch.object(brain_chat, "ask", lambda q: asked.append(q) or "Use pip.\nUSED: 1"):
            plain = self.call("/api/chat", "owner", {"chat": "", "message": "install with pip?"})[1]
            found = self.call("/api/chat", "owner", {"chat": plain["chat"], "message": "install with pip?",
                                                    "knowledge": True})[1]
        self.assertEqual((asked[0], plain["answer"]), ("install with pip?", "Use pip."))
        self.assertNotIn("USED", found["answer"])
        self.assertIn("Install Matrix CLI with pip.", asked[1])
        self.assertTrue(asked[1].endswith("install with pip?"))
        self.assertIn("[Install](https://example.org/install)", found["answer"])

    def test_long_questions_still_fit(self):
        hits = [{"title": "t", "url": "https://example.org/", "text": "w " * 2000}] * 5
        message = "z" * brain_chat.MAX_MESSAGE
        found = brain_chat.excerpts(hits, brain_chat.MAX_QUESTION - len(message) - 700)
        history = [{"role": "user", "content": "x" * 900}] * 5
        self.assertLessEqual(len(brain_chat.with_history(history, message, found)), brain_chat.MAX_QUESTION)
