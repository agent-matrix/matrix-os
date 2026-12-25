"""The Claude Code connector, spoken to over stdio as a client does."""
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from tests import test_brain_server as gateway

ROOT = Path(__file__).resolve().parents[1]


class ConnectorTest(unittest.TestCase):
    setUp = gateway.BrainTest.setUp
    tearDown = gateway.BrainTest.tearDown
    call = gateway.BrainTest.call

    def ask(self, *messages, token="claude-code", url=None):
        env = {**os.environ, "MATRIX_OS_URL": url or self.url, "HF_TOKEN": "",
               "MATRIX_OS_TOKEN": gateway.TOKENS[token] if token else "${MATRIX_OS_TOKEN}"}
        server = json.loads((ROOT / ".mcp.json").read_text())["mcpServers"]["matrix-os"]
        lines = [m if isinstance(m, str) else json.dumps({"jsonrpc": "2.0", "id": i, **m}) for i, m in enumerate(messages, 1)]
        done = subprocess.run([sys.executable, *server["args"]], input="\n".join(lines) + "\n", env=env, cwd=ROOT,
                              capture_output=True, text=True, timeout=30)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        return [json.loads(line) for line in done.stdout.splitlines()]

    def tool(self, name, arguments=None, **kw):
        result = self.ask({"method": "tools/call", "params": {"name": name, "arguments": arguments or {}}}, **kw)[0]["result"]
        text = result["content"][0]["text"]
        return text if result["isError"] else json.loads(text)

    def task(self):
        code, _ = self.call("/v1/tasks", "owner", {"id": "t1", "event_id": "c1", "goal": "Do it", "target": "a/b",
                                                   "engineer": "claude-code", "verifier": "dot"})
        self.assertEqual(code, 200)

    def test_protocol(self):
        first, tools, unknown, broken = self.ask(
            {"method": "initialize", "params": {"protocolVersion": "2025-03-26"}}, {"method": "tools/list"},
            {"method": "nope"}, "not json")
        self.assertEqual(first["result"]["protocolVersion"], "2025-03-26")
        names = {t["name"] for t in tools["result"]["tools"]}
        self.assertEqual(names, {"systems_status", "run_tests", "dashboard_status", "list_tasks", "read_task",
                                 "record_implementation", "search_knowledge"})
        self.assertEqual((unknown["error"]["code"], broken["error"]["code"]), (-32601, -32700))

    def test_notifications_get_no_answer(self):
        self.assertEqual(self.ask(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"})), [])

    def test_ledger(self):
        self.task()
        self.assertEqual(self.tool("dashboard_status")["signed_in_as"]["role"], "engineer")
        self.assertEqual([t["id"] for t in self.tool("list_tasks")["tasks"]], ["t1"])
        report = {"id": "t1", "commit": "a" * 40, "summary": "Done."}
        self.assertTrue(self.tool("record_implementation", report)["dry_run"])
        self.assertEqual(self.tool("read_task", {"id": "t1"})["status"], "awaiting_implementation")
        self.tool("record_implementation", {**report, "write": True})
        self.assertEqual(self.tool("read_task", {"id": "t1"})["status"], "awaiting_qa")

    def test_errors_are_clear_and_hold_no_token(self):
        self.assertIn("MATRIX_OS_TOKEN", self.tool("list_tasks", token=None))
        self.assertIn("invalid task id", self.tool("read_task", {"id": "../../api/session"}))
        self.assertIn("40-character", self.tool("record_implementation", {"id": "t1", "commit": "abc", "summary": "x"}))
        self.assertIn("https", self.tool("list_tasks", url="http://example.com"))
        gone = self.tool("list_tasks", url="http://127.0.0.1:9")
        self.assertIn("can't be reached", gone)
        self.assertNotIn(gateway.TOKENS["claude-code"], gone)

    def test_run_tests(self):
        out = self.tool("run_tests", {"file": "test_mcp_sample.py"})
        self.assertIn("no such test file", out)


if __name__ == "__main__":
    unittest.main()
