"""OllaBridge with its backup, the /mcp address and the traces of chat answers."""
import json
import os
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from matrix_os import brain_chat, brain_knowledge, brain_monitor, brain_systems
from tests import test_brain_server as gateway

ENV = {"OLLABRIDGE_API_KEY": "bridge-key", "LANGFUSE_PUBLIC_KEY": "pk", "LANGFUSE_SECRET_KEY": "sk"}


class Peer(BaseHTTPRequestHandler):
    """OllaBridge, Matrix AI and Langfuse in one."""

    def log_message(self, *a):
        pass

    def handle_any(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"null")
        self.server.seen.append((self.path, self.headers.get("Authorization"), body))
        status, out = 200, {}
        if self.path == "/v1/models":
            status, out = self.server.models, {"data": [1, 2, 3]}
        elif self.path == "/v1/chat/completions":
            status, out = self.server.chat, {"model": "sample-1", "choices": [{"message": {"content": "from the bridge"}}]}
        elif self.path == "/api/public/projects":
            status, out = self.server.projects, {"data": [{"id": "p/1", "name": "Mine"}]}
        elif self.path == "/v1/chat":
            out = {"answer": "from the backup"}
        data = json.dumps(out).encode()
        self.send_response(status)
        if status == 302:
            self.send_header("Location", "/stolen")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    do_GET = do_POST = handle_any


class ConnectorsTest(unittest.TestCase):
    call = gateway.BrainTest.call
    tearDown = gateway.BrainTest.tearDown

    def setUp(self):
        gateway.BrainTest.setUp(self)
        self.peer = ThreadingHTTPServer(("127.0.0.1", 0), Peer)
        self.peer.seen, self.peer.chat, self.peer.models, self.peer.projects = [], 200, 200, 200
        threading.Thread(target=self.peer.serve_forever, daemon=True).start()
        self.addCleanup(self.peer.server_close)
        self.addCleanup(self.peer.shutdown)
        base = f"http://127.0.0.1:{self.peer.server_address[1]}"
        env = patch.dict(os.environ, {**ENV, "OLLABRIDGE_URL": base + "/v1", "MATRIX_AI_URL": base, "LANGFUSE_BASE_URL": base})
        env.start()
        self.addCleanup(env.stop)
        brain_chat._state.update(at=None, data=None)

    def send(self, message="hello", chat=""):
        code, out = self.call("/api/chat", "owner", {"chat": chat, "message": message})
        self.assertEqual(code, 200, out)
        return out

    def seen(self, path, count=1):
        for _ in range(100):
            got = [s for s in self.peer.seen if s[0] == path]
            if len(got) >= count:
                return got
            time.sleep(0.02)
        self.fail(f"{path} was not called: {self.peer.seen}")

    def test_ollabridge_answers_first(self):
        first = self.send("My server is kiwi")
        self.assertEqual((first["answer"], first["by"]), ("from the bridge", "OllaBridge (sample-1)"))
        self.send("Its name?", first["chat"])
        _path, auth, body = self.seen("/v1/chat/completions", 2)[1]
        self.assertEqual(auth, "Bearer bridge-key")
        self.assertEqual([m["role"] for m in body["messages"]], ["system", "user", "assistant", "user"])
        self.assertEqual(body["model"], "free-best")
        self.assertFalse([s for s in self.peer.seen if s[0] == "/v1/chat"])

    def test_the_backup_answers_when_ollabridge_fails(self):
        for status in (401, 429, 500, 302):
            self.peer.chat = status
            out = self.send()
            self.assertEqual(out["answer"], "from the backup", status)
            self.assertIn("OllaBridge did not answer", out["by"])
        self.assertFalse([s for s in self.peer.seen if s[0] == "/stolen"])
        self.assertTrue(all(s[1] != "Bearer bridge-key" for s in self.peer.seen if s[0] == "/v1/chat"))

    def test_without_a_key_nothing_goes_to_ollabridge(self):
        with patch.dict(os.environ, {"OLLABRIDGE_API_KEY": ""}):
            self.assertEqual(self.send()["by"], "Matrix AI")
            self.assertFalse(self.call("/api/connectors", "owner")[1]["ollabridge"]["configured"])
        self.assertFalse([s for s in self.peer.seen if s[0].startswith("/v1/chat/c")])

    def test_each_answer_is_traced_without_its_text(self):
        chat = self.send("a private question")["chat"]
        span = self.seen("/api/public/otel/v1/traces")[0][2]["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
        values = {a["key"]: a["value"]["stringValue"] for a in span["attributes"]}
        self.assertEqual((span["name"], values["langfuse.observation.model.name"]), ("Matrix OS chat, OllaBridge", "sample-1"))
        self.assertEqual(values["langfuse.session.id"], chat)
        self.assertNotIn("private question", json.dumps(span))
        self.assertNotIn("from the bridge", json.dumps(span))

    def test_the_text_is_stored_only_when_asked_for(self):
        self.assertFalse(self.call("/api/session", "owner")[1]["chats_recorded"])
        with patch.dict(os.environ, {"LANGFUSE_STORE_TEXT": "true"}):
            self.send("Where is kiwi? My password is hunter2, mail me@example.org")
            self.assertTrue(self.call("/api/session", "owner")[1]["chats_recorded"])
            self.assertIn("with question and answer", self.settings()[1]["Langfuse"]["about"])
            span = json.dumps(self.seen("/api/public/otel/v1/traces")[0][2])
        self.assertIn("Where is kiwi?", span)
        self.assertIn("from the bridge", span)
        self.assertNotIn("hunter2", span)
        self.assertNotIn("me@example.org", span)

    def test_langfuse_problems_do_not_reach_the_chat(self):
        with patch.dict(os.environ, {"LANGFUSE_BASE_URL": "http://127.0.0.1:9"}):
            self.assertEqual(self.send()["answer"], "from the bridge")
        with patch.dict(os.environ, {"LANGFUSE_SECRET_KEY": ""}):
            brain_monitor.record("x", 1)

    def settings(self):
        code, out = self.call("/api/settings", "owner")
        self.assertEqual(code, 200, out)
        return out, {x["name"]: x for g in out["groups"] for x in g["items"]}

    def test_settings_link_every_service_and_show_no_value(self):
        env = {"TURSO_DATABASE_URL": "libsql://brain-acme.example.turso.io", "TURSO_AUTH_TOKEN": "turso-secret",
               "SPACE_ID": "acme/os", "QDRANT_URL": "http://127.0.0.1:9", "QDRANT_API_KEY": "qdrant-secret"}
        with patch.dict(os.environ, env):
            out, items = self.settings()
        self.assertEqual((items["Turso"]["url"], items["Turso"]["detail"]), ("https://app.turso.tech/acme", "Database: brain"))
        self.assertTrue(items["Langfuse"]["url"].endswith("/project/p%2F1/traces"))
        self.assertEqual(items["Langfuse"]["state"], ["ok", "Connected"])
        self.assertEqual(items["Qdrant"]["state"][0], "bad")
        self.assertEqual(out["settings_url"], "https://huggingface.co/spaces/acme/os/settings")
        self.assertTrue(all(x["url"].startswith(("https://", "http://127.0.0.1")) for x in items.values()))
        shown = json.dumps(out)
        for value in ("turso-secret", "qdrant-secret", "bridge-key", "example.turso.io"):
            self.assertNotIn(value, shown)

    def test_settings_report_problems_and_are_for_the_operator(self):
        self.peer.projects = 401
        self.assertEqual(self.settings()[1]["Langfuse"]["state"], ["bad", "Problem"])
        self.assertEqual(self.settings()[1]["Turso"]["state"], ["bad", "Not set up"])
        self.assertEqual(self.call("/api/settings", "claude-code")[0], 403)
        self.assertEqual(self.call("/api/settings")[0], 401)

    def test_a_follow_up_is_looked_up_with_the_questions_before_it(self):
        earlier = ["old", "What is MatrixHub?"]
        for text in ("How do I install it?", "And on Windows?", "come posso installarlo sul server?"):
            self.assertIn("MatrixHub", brain_chat.search_text(text, earlier))
        self.assertEqual(brain_chat.search_text("What port does Guardian listen on?", earlier), "What port does Guardian listen on?")

    def test_only_the_documents_used_are_linked(self):
        hits = [{"title": f"a/doc-{n}.md", "url": f"https://example.org/{n}", "text": "x"} for n in (1, 2, 3)]
        self.assertEqual(brain_chat.finish("Yes.\n\nUSED: 2", hits), "Yes.\n\nSources: [a/doc-2.md](https://example.org/2)")
        for end in ("USED: none", "**USED:** none", "USED: 9", "used: 0"):
            self.assertEqual(brain_chat.finish("Hello!\n" + end, hits), "Hello!", end)
        self.assertEqual(brain_chat.finish("No line, `a[1]`", hits), "No line, `a[1]`")

    def test_small_talk_is_not_looked_up(self):
        for text in ("Hello how are you", "hi!", "Thanks", "ciao, come stai?", "Good morning"):
            self.assertTrue(brain_chat.small_talk(text), text)
        for text in ("hello-sse-server", "Hi, how do I install Matrix CLI?", "ok restart it", "why?"):
            self.assertFalse(brain_chat.small_talk(text), text)

    def test_the_chat_knows_the_last_check_and_never_waits_for_one(self):
        brain_systems.reset_cache()
        self.assertEqual(brain_chat.status_note(), "")
        with patch.object(brain_systems._services, "data", {"items": [{"name": "Hub API", "detail": "Working"}]}):
            self.send()
            self.assertIn("docker logs --tail 60 matrix-hub", brain_chat.SYSTEM)
            self.assertIn("Hub API: Working", self.seen("/v1/chat/completions")[0][2]["messages"][0]["content"])

    def test_a_failing_search_does_not_stop_the_chat(self):
        failing = patch("matrix_os.brain_knowledge.Engine.search", side_effect=brain_knowledge.KnowledgeError("down"))
        with failing:
            code, out = self.call("/api/chat", "owner", {"chat": "", "message": "a question", "knowledge": True})
        self.assertEqual((code, out["answer"]), (200, "from the bridge"))
        self.assertIn("without your knowledge", out["by"])

    def test_overview(self):
        code, out = self.call("/api/connectors", "owner")
        self.assertEqual((code, out["ollabridge"]["ok"]), (200, True))
        self.assertNotIn("bridge-key", json.dumps(out))
        self.assertEqual(self.call("/api/connectors", "dot")[0], 403)
        brain_chat._state.update(at=None)
        self.peer.models = 401
        self.assertEqual(self.call("/api/connectors", "owner")[1]["ollabridge"]["detail"], "It refused the key")

    def test_the_tokens_for_the_command_are_for_the_operator_on_request(self):
        ids = json.dumps({"owner": {"role": "operator", "token": gateway.TOKENS["owner"]},
                          "claude-code": {"role": "engineer", "token": gateway.TOKENS["claude-code"]}})
        with patch.dict(os.environ, {"MATRIX_BRAIN_IDENTITIES": ids, "HF_READ_TOKEN": "hf_abc"}):
            for actor in ("claude-code", "dot"):
                self.assertEqual(self.call("/api/connectors/access", actor, {})[0], 403)
            self.assertEqual(self.call("/api/connectors/access", None, {})[0], 401)
            self.assertEqual(self.call("/api/connectors/access", "owner")[0], 405)
            code, out = self.call("/api/connectors/access", "owner", {})
            self.assertEqual((code, out), (200, {"matrix": gateway.TOKENS["claude-code"], "hugging_face": "hf_abc"}))
            self.assertNotIn("hf_abc", json.dumps(self.call("/api/connectors", "owner")[1]))
        with patch.dict(os.environ, {"MATRIX_BRAIN_IDENTITIES": ids, "HF_READ_TOKEN": 'hf_a"; rm'}):
            self.assertIsNone(self.call("/api/connectors/access", "owner", {})[1]["hugging_face"])

    # /mcp

    def rpc(self, method, params=None, actor="claude-code"):
        return self.call("/mcp", actor, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}})

    def tool(self, name, arguments=None, actor="claude-code"):
        result = self.rpc("tools/call", {"name": name, "arguments": arguments or {}}, actor)[1]["result"]
        text = result["content"][0]["text"]
        return text if result["isError"] else json.loads(text)

    def test_mcp_needs_a_token_and_no_browser(self):
        self.assertEqual(self.rpc("ping", actor=None)[0], 401)
        self.assertEqual(self.call("/mcp", "dot")[0], 405)
        req = Request(self.url + "/mcp", data=b'{"jsonrpc":"2.0","id":1,"method":"ping"}', headers={
            "X-Matrix-Token": gateway.TOKENS["dot"], "Content-Type": "application/json", "Origin": "https://evil.example"})
        with self.assertRaises(HTTPError) as refused:
            urlopen(req, timeout=3)
        self.assertEqual(refused.exception.code, 403)

    def test_mcp_notification(self):
        req = Request(self.url + "/mcp", data=b'{"jsonrpc":"2.0","method":"notifications/initialized"}', headers={
            "X-Matrix-Token": gateway.TOKENS["dot"], "Content-Type": "application/json"})
        with urlopen(req, timeout=3) as resp:
            self.assertEqual((resp.status, resp.read()), (202, b""))

    def test_mcp_tools_follow_the_role(self):
        def names(actor):
            return {t["name"] for t in self.rpc("tools/list", actor=actor)[1]["result"]["tools"]}
        common = {"systems_status", "list_tasks", "read_task", "search_knowledge"}
        self.assertEqual(names("owner"), common)
        self.assertEqual(names("claude-code"), common | {"record_implementation", "terminal_request",
                                                                  "terminal_status", "terminal_run"})
        self.assertEqual(names("dot"), common | {"record_verification"})
        self.assertEqual(self.rpc("tools/call", {"name": "record_verification"})[1]["error"]["code"], -32602)

    def test_mcp_full_loop(self):
        self.call("/v1/tasks", "owner", {"id": "t1", "event_id": "c1", "goal": "Do it", "target": "a/b",
                                         "engineer": "claude-code", "verifier": "dot"})
        self.assertEqual([t["id"] for t in self.tool("list_tasks")["tasks"]], ["t1"])
        self.assertIn("missing", self.tool("record_implementation", {"id": "t1"}))
        self.tool("record_implementation", {"id": "t1", "commit": "a" * 40, "summary": "Done."})
        event = self.tool("read_task", {"id": "t1"}, "dot")["events"][-1]["id"]
        self.tool("record_verification", {"id": "t1", "implementation_event": event, "commit": "a" * 40,
                                          "outcome": "PASS", "summary": "Checked."}, "dot")
        self.assertEqual(self.tool("read_task", {"id": "t1"}, "owner")["status"], "qa_passed")


if __name__ == "__main__":
    unittest.main()
