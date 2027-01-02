"""An assistant gets a server only after the operator types its code, and only for a while."""
import json
import os
import socket
import threading
import time
import unittest
from unittest.mock import patch

import paramiko

from tests import test_brain_server as gateway
from tests.test_brain_terminal import pem

REASON = "Read the service logs to find why search is slow."


class ExecSsh:
    """Runs nothing: answers a few known commands and remembers them."""

    def __init__(self, key):
        self.key, self.host_key, self.commands, self.links = key, paramiko.RSAKey.generate(2048), [], []
        self.sock = socket.create_server(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self.accept, daemon=True).start()

    def accept(self):
        while True:
            try:
                client, _ = self.sock.accept()
            except OSError:
                return
            fake = self

            class Server(paramiko.ServerInterface):
                def get_allowed_auths(self, username):
                    return "publickey"

                def check_auth_publickey(self, username, key):
                    return paramiko.AUTH_SUCCESSFUL if key == fake.key else paramiko.AUTH_FAILED

                def check_channel_request(self, kind, chanid):
                    return paramiko.OPEN_SUCCEEDED

                def check_channel_exec_request(self, channel, command):
                    fake.commands.append(command.decode())
                    threading.Thread(target=fake.answer, args=(channel, command.decode()), daemon=True).start()
                    return True
            transport = paramiko.Transport(client)
            transport.add_server_key(self.host_key)
            self.links.append(transport)
            try:
                transport.start_server(server=Server())
            except Exception:
                pass

    @staticmethod
    def answer(channel, command):
        time.sleep(0.05)
        if command == "wait":
            time.sleep(4)
        channel.sendall(b"x" * 30_000 + b"END" if command == "long" else b"up 3 days\n")
        channel.send_exit_status(3 if command == "false" else 0)
        channel.close()


class AccessTest(unittest.TestCase):
    call = gateway.BrainTest.call

    def setUp(self):
        gateway.BrainTest.setUp(self)
        self.key = paramiko.ECDSAKey.generate()
        self.ssh = ExecSsh(self.key)
        self.addCleanup(self.ssh.sock.close)
        env = patch.dict(os.environ, {"MATRIX_TERMINAL_ALLOW_LOCAL": "1"})
        env.start()
        self.addCleanup(env.stop)
        found = self.call("/api/terminal/identify", "owner", {"host": "127.0.0.1", "port": self.ssh.port})[1]
        self.server_id = self.call("/api/terminal/servers", "owner", {
            "name": "Hub", "host": "127.0.0.1", "port": self.ssh.port, "username": "ubuntu",
            "fingerprint": found["fingerprint"]})[1]["id"]

    tearDown = gateway.BrainTest.tearDown

    def tool(self, name, actor="claude-code", **arguments):
        answer = self.call("/mcp", actor, {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                           "params": {"name": name, "arguments": arguments}})[1]
        if "error" in answer:
            return answer["error"]["message"]
        text = answer["result"]["content"][0]["text"]
        return text if answer["result"]["isError"] else json.loads(text)

    def approve(self, ask, actor="owner", **changes):
        body = {"code": ask["code"], "server": self.server_id, "minutes": 15, "key": pem(self.key), "password": "",
                "passphrase": "", **changes}
        return self.call(f"/api/access/{ask['access']}/approve", actor, body)

    def test_ask_approve_run_and_stop(self):
        ask = self.tool("terminal_request", reason=REASON)
        self.assertRegex(ask["code"], r"^[A-Z2-9]{6}$")
        self.assertIn("not approved", self.tool("terminal_run", access=ask["access"], command="uptime"))
        seen = self.call("/api/access", "owner")[1]
        self.assertEqual(seen["items"][0]["reason"], REASON)
        self.assertNotIn(ask["code"], json.dumps(seen))   # the page must not reveal it
        self.assertEqual(self.approve(ask, code=ask["code"].lower())[0], 200)
        self.assertEqual(self.tool("terminal_status", access=ask["access"])["status"], "open")
        self.assertEqual(self.tool("terminal_run", access=ask["access"], command="uptime"),
                         {"exit_code": 0, "timed_out": False, "output": "up 3 days\n", "shortened": False})
        self.assertEqual(self.tool("terminal_run", access=ask["access"], command="false")["exit_code"], 3)
        long = self.tool("terminal_run", access=ask["access"], command="long")
        self.assertTrue(long["shortened"] and long["output"].endswith("END") and len(long["output"]) == 20_000)
        self.assertTrue(self.tool("terminal_run", access=ask["access"], command="wait", seconds=1)["timed_out"])
        self.assertEqual(self.call(f"/api/access/{ask['access']}/revoke", "owner", {})[0], 200)
        self.assertIn("ended this access", self.tool("terminal_run", access=ask["access"], command="late"))
        self.assertNotIn("late", self.ssh.commands)
        log = self.call("/api/access", "owner")[1]["log"]
        self.assertEqual([r["kind"] for r in reversed(log)],
                         ["requested", "approved", "command", "command", "command", "command", "revoked"])
        self.assertNotIn("up 3 days", json.dumps(log))
        self.assertNotIn("PRIVATE KEY", json.dumps(log))

    def test_only_the_operator_decides_and_only_the_asker_uses_it(self):
        ask = self.tool("terminal_request", reason=REASON)
        for actor in ("claude-code", "dot"):
            self.assertEqual(self.call("/api/access", actor)[0], 403)
            self.assertEqual(self.approve(ask, actor=actor)[0], 403)
        self.assertEqual(self.tool("terminal_request", actor="dot", reason=REASON), "unknown tool or invalid arguments")
        self.assertEqual(self.tool("terminal_run", actor="owner", access=ask["access"], command="id"), "unknown tool or invalid arguments")
        self.assertIn("already", self.tool("terminal_request", reason=REASON))
        self.assertIn("no such access", self.tool("terminal_status", access="acc_other"))
        self.assertIn("10 to 500", self.tool("terminal_request", reason="logs"))

    def test_the_page_shows_when_an_assistant_connected(self):
        used = lambda: {p["name"]: p["last_used"] for p in self.call("/api/people", "owner")[1]["people"]}["claude-code"]
        self.assertIsNone(used())
        self.tool("systems_status")
        self.assertTrue(used())

    def test_taking_the_permission_away_closes_the_open_server(self):
        ask = self.tool("terminal_request", reason=REASON)
        self.assertEqual(self.approve(ask)[0], 200)
        self.assertEqual(self.call("/api/people/claude-code/update", "owner",
                                   {"active": True, "permissions": {"knowledge": True, "servers": False}})[0], 200)
        self.assertEqual(self.call("/api/access", "owner")[1]["items"], [])
        self.assertIn("unknown tool", self.tool("terminal_run", access=ask["access"], command="id"))

    def test_wrong_codes_close_the_request(self):
        ask = self.tool("terminal_request", reason=REASON)
        codes = [self.approve(ask, code="AAAAAA")[0] for _ in range(5)]
        self.assertEqual(codes, [400, 400, 400, 400, 410])
        self.assertEqual(self.approve(ask)[0], 410)
        self.assertEqual(self.tool("terminal_status", access=ask["access"])["status"], "denied")
        self.assertEqual(self.ssh.links[1:], [])   # no sign-in was tried with a wrong code

    def test_deny_wrong_key_and_bad_input(self):
        ask = self.tool("terminal_request", reason=REASON)
        self.assertEqual(self.approve(ask, key=pem(paramiko.ECDSAKey.generate()))[0], 400)
        self.assertEqual(self.approve(ask, minutes=600)[0], 400)
        self.assertEqual(self.approve(ask, key="")[0], 400)
        self.assertEqual(self.tool("terminal_status", access=ask["access"])["status"], "waiting")
        self.assertEqual(self.call(f"/api/access/{ask['access']}/deny", "owner", {})[0], 200)
        self.assertIn("said no", self.tool("terminal_run", access=ask["access"], command="id"))
        self.assertEqual(self.ssh.commands, [])


class PasswordSetupTest(unittest.TestCase):
    call = gateway.BrainTest.call
    setUp, tearDown = gateway.BrainTest.setUp, gateway.BrainTest.tearDown

    def test_setup_gives_settings_that_then_work(self):
        from matrix_os import brain_auth
        body = {"email": "Me@Example.com", "password": "a long fixture password"}
        self.assertEqual(self.call("/api/password-setup", "claude-code", body)[0], 403)
        self.assertEqual(self.call("/api/password-setup", "owner", {**body, "password": "short"})[0], 400)
        self.assertEqual(self.call("/api/password-setup", "owner", {**body, "email": "nobody"})[0], 400)
        code, out = self.call("/api/password-setup", "owner", body)
        self.assertEqual(code, 200)
        self.assertNotIn(body["password"], json.dumps(out))
        self.assertEqual(out["settings"]["MATRIX_ADMIN_IDENTITY"], "owner")   # only needed when it isn't "operator"
        with patch.dict(os.environ, out["settings"]):
            login = brain_auth.AdminLogin(gateway.Identities(gateway.SPEC))
        self.assertEqual(login.authenticate("me@example.com", body["password"]), ("owner", "operator"))
        self.assertIsNone(login.authenticate("me@example.com", "another long password"))


class ExpiryTest(unittest.TestCase):
    def test_time_ends_access_and_requests(self):
        from contextlib import contextmanager
        from matrix_os import brain_access
        now, rows = [0.0], []

        @contextmanager
        def connection():
            yield type("Db", (), {"execute": staticmethod(lambda _q, v=(): rows.append(v))})()

        class Link:
            closed = False

            def is_active(self):
                return not self.closed

            def close(self):
                self.closed = True

        desk, link = brain_access.AccessDesk(connection, clock=lambda: now[0]), Link()
        first = desk.request("a", REASON)
        now[0] = 601
        self.assertEqual(desk.status("a", first.id)["status"], "expired")
        second = desk.request("a", REASON)
        with patch.object(brain_access, "sign_in", lambda *_a: link), patch.object(brain_access.threading, "Timer"):
            desk.approve("op", second.id, second.code, {"name": "Hub"}, 15, "key")
        self.assertEqual(desk.status("a", second.id)["seconds_left"], 900)
        now[0] += 900
        with self.assertRaises(brain_access.TerminalError):
            desk.run("a", second.id, "uptime")
        time.sleep(0.05)
        self.assertTrue(link.closed)
        self.assertEqual([r[4] for r in rows], ["requested", "expired", "requested", "approved", "expired"])


if __name__ == "__main__":
    unittest.main()
