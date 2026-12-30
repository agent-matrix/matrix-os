"""SSH terminal and chat, against a local SSH server and a fake Matrix AI."""
import io
import json
import os
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import paramiko

from matrix_os import brain_chat, brain_terminal
from tests import test_brain_server as gateway


def pem(key, password=None):
    out = io.StringIO()
    key.write_private_key(out, password=password)
    return out.getvalue()


class FakeSsh:
    """Accepts one key and one password; its shell repeats what it receives."""

    def __init__(self, key):
        self.key, self.host_key = key, paramiko.RSAKey.generate(2048)
        self.logins, self.sizes = [], []
        self.sock = socket.create_server(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self.accept, daemon=True).start()

    def accept(self):
        while True:
            try:
                client, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self.serve, args=(client,), daemon=True).start()

    def serve(self, client):
        fake = self

        class Server(paramiko.ServerInterface):
            def get_allowed_auths(self, username):
                return "publickey,password"

            def check_auth_publickey(self, username, key):
                fake.logins.append(("key", username))
                return paramiko.AUTH_SUCCESSFUL if key == fake.key and username == "ubuntu" else paramiko.AUTH_FAILED

            def check_auth_password(self, username, password):
                fake.logins.append(("password", username))
                return paramiko.AUTH_SUCCESSFUL if password == "right" else paramiko.AUTH_FAILED

            def check_channel_request(self, kind, chanid):
                return paramiko.OPEN_SUCCEEDED

            def check_channel_pty_request(self, channel, term, width, height, *_):
                fake.sizes.append((width, height))
                return True

            def check_channel_window_change_request(self, channel, width, height, *_):
                fake.sizes.append((width, height))
                return True

            def check_channel_shell_request(self, channel):
                return True
        transport = paramiko.Transport(client)
        transport.add_server_key(self.host_key)
        try:
            transport.start_server(server=Server())
            channel = transport.accept(5)
            if channel is None:
                return
            channel.sendall(b"ready\r\n")
            while True:
                data = channel.recv(4096)
                if not data or data == b"exit\r":
                    channel.close()
                    return
                channel.sendall(b"<" + data + b">")
        except Exception:
            pass
        finally:
            transport.close()


class TerminalTest(unittest.TestCase):
    call = gateway.BrainTest.call

    def setUp(self):
        gateway.BrainTest.setUp(self)
        self.key = paramiko.ECDSAKey.generate()
        self.ssh = FakeSsh(self.key)
        self.addCleanup(self.ssh.sock.close)
        env = patch.dict(os.environ, {"MATRIX_TERMINAL_ALLOW_LOCAL": "1"})
        env.start()
        self.addCleanup(env.stop)

    tearDown = gateway.BrainTest.tearDown

    def add(self, **changes):
        code, found = self.call("/api/terminal/identify", "owner", {"host": "127.0.0.1", "port": self.ssh.port})
        self.assertEqual(code, 200)
        body = {"name": "Test", "host": "127.0.0.1", "port": self.ssh.port, "username": "ubuntu",
                "fingerprint": found["fingerprint"], **changes}
        code, out = self.call("/api/terminal/servers", "owner", body)
        self.assertEqual(code, 200, out)
        return out["id"]

    def open(self, server, actor="owner", **changes):
        return self.call("/api/terminal/open", actor, {
            "server": server, "key": pem(self.key), "password": "", "passphrase": "", "cols": 90, "rows": 30, **changes})

    def read(self, session, after=0, until=b">", token="owner"):
        req = Request(f"{self.url}/api/terminal/{session}/stream?after={after}",
                      headers={"X-Matrix-Token": gateway.TOKENS[token]})
        got = b""
        with urlopen(req, timeout=5) as resp:
            while until not in got:
                part = resp.read1(1000)
                if not part:
                    break
                got += part
        return got

    def test_session_from_open_to_close(self):
        server = self.add()
        code, out = self.open(server)
        self.assertEqual(code, 200, out)
        sid = out["id"]
        self.assertEqual(self.read(sid, until=b"\n"), b"ready\r\n")
        self.assertEqual(self.call(f"/api/terminal/{sid}/input", "owner", {"data": "h\u00e9"})[0], 200)
        self.assertEqual(self.read(sid, after=7), "<h\u00e9>".encode())   # continues where the page stopped
        self.assertEqual(self.call(f"/api/terminal/{sid}/resize", "owner", {"cols": 100, "rows": 40})[0], 200)
        self.call(f"/api/terminal/{sid}/input", "owner", {"data": "x"})
        self.read(sid, after=7, until=b"<x>")
        self.assertEqual(self.ssh.sizes, [(90, 30), (100, 40)])
        self.assertIsNotNone(self.call("/api/terminal/servers", "owner")[1]["servers"][0]["last_used_at"])
        self.assertEqual(self.call(f"/api/terminal/{sid}/close", "owner", {})[0], 200)
        self.assertEqual(self.call(f"/api/terminal/{sid}/input", "owner", {"data": "x"})[0], 410)

    def test_ends_when_the_server_ends_it(self):
        sid = self.open(self.add())[1]["id"]
        self.call(f"/api/terminal/{sid}/input", "owner", {"data": "exit\r"})
        got = self.read(sid, until=b"never")
        with self.assertRaises(HTTPError) as gone:
            self.read(sid, after=len(got))
        self.assertEqual(gone.exception.code, 410)

    def test_operators_only_and_own_sessions_only(self):
        server = self.add()
        sid = self.open(server)[1]["id"]
        for actor, code in ((None, 401), ("claude-code", 403), ("dot", 403)):
            self.assertEqual(self.call("/api/terminal/servers", actor)[0], code)
            self.assertEqual(self.open(server, actor=actor)[0], code)
            self.assertEqual(self.call(f"/api/terminal/{sid}/input", actor, {"data": "x"})[0], code)
        with self.assertRaises(brain_terminal.TerminalError):
            brain_terminal.Terminals().get("owner", sid)
        self.assertFalse(self.call("/api/session", "dot")[1]["terminal"])
        self.assertTrue(self.call("/api/session", "owner")[1]["terminal"])

    def test_changed_server_identity_stops_before_sign_in(self):
        server = self.add(fingerprint="SHA256:" + "A" * 43)
        code, out = self.open(server)
        self.assertEqual(code, 409)
        self.assertIn("identity has changed", out["message"])
        self.assertEqual(self.ssh.logins, [])   # no credential was sent

    def test_wrong_credentials(self):
        server = self.add()
        self.assertEqual(self.open(server, key=pem(paramiko.ECDSAKey.generate()))[0], 400)
        self.assertEqual(self.open(server, key="", password="wrong")[0], 400)
        self.assertEqual(self.open(server, key="hello")[0], 400)
        self.assertEqual(self.open(server, key="")[0], 400)
        self.assertEqual(self.open(server, key="", password="right")[0], 200)

    def test_nothing_secret_is_stored(self):
        self.open(self.add(), key="", password="right")
        everything = Path(self.path).read_bytes()
        self.assertNotIn(b"right", everything)
        self.assertNotIn(b"PRIVATE KEY", everything)

    def test_passphrases(self):
        text = pem(self.key, "secret words")
        with self.assertRaisesRegex(brain_terminal.TerminalError, "has a passphrase"):
            brain_terminal.load_key(text)
        with self.assertRaisesRegex(brain_terminal.TerminalError, "could not be read"):
            brain_terminal.load_key(text, "wrong")
        self.assertEqual(brain_terminal.load_key(text, "secret words"), self.key)

    @unittest.skipUnless(shutil.which("puttygen"), "putty-tools is not installed")
    def test_putty_keys(self):
        with tempfile.TemporaryDirectory() as d:
            source, ppk, phrase = Path(d, "k"), Path(d, "k.ppk"), Path(d, "p")
            phrase.write_text("secret words")
            for version in ("2", "3"):
                # several ECDSA keys: an older export format broke about half of them
                for kind in (paramiko.RSAKey.generate(2048), *(paramiko.ECDSAKey.generate() for _ in range(6))):
                    source.write_text(pem(kind))
                    make = ["puttygen", str(source), "-O", "private", "-o", str(ppk), "--ppk-param", "version=" + version]
                    subprocess.run([*make, "--new-passphrase", "/dev/null"], check=True)
                    self.assertEqual(brain_terminal.load_key(ppk.read_text()), kind)
                    self.assertEqual(brain_terminal.load_key(ppk.read_text().replace("\n", "\r\n")), kind)
                    subprocess.run([*make, "--new-passphrase", str(phrase)], check=True)
                    with self.assertRaisesRegex(brain_terminal.TerminalError, "has a passphrase"):
                        brain_terminal.load_key(ppk.read_text())
                    with self.assertRaisesRegex(brain_terminal.TerminalError, "could not be read"):
                        brain_terminal.load_key(ppk.read_text(), "wrong")
                    self.assertEqual(brain_terminal.load_key(ppk.read_text(), "secret words"), kind)

    def test_space_limits(self):
        with patch.dict(os.environ, {"SPACE_ID": "a/b"}):
            code, out = self.call("/api/terminal/identify", "owner", {"host": "example.com", "port": 22})
            self.assertEqual(code, 400)
            self.assertIn("8080", out["message"])
            self.assertEqual(self.call("/api/session", "owner")[1]["ssh_port"], 8080)
            for host in ("127.0.0.1", "10.0.0.1", "169.254.169.254", "::1"):
                with self.assertRaisesRegex(brain_terminal.TerminalError, "private"):
                    brain_terminal.resolve(host, 8080)

    def test_abandoned_session_is_closed(self):
        with patch.object(brain_terminal, "ABANDONED_SECONDS", 0), patch.object(brain_terminal.Session, "_pump"):
            session = brain_terminal.Session("owner", unittest.mock.Mock(), unittest.mock.Mock())
        session.channel.recv.side_effect = socket.timeout
        session.read_at = time.monotonic() - 1
        with patch.object(brain_terminal, "ABANDONED_SECONDS", 0):
            session._pump()
        self.assertTrue(session.closed)

    def test_output_buffer_is_bounded(self):
        session = brain_terminal.Session.__new__(brain_terminal.Session)
        session.changed, session.data, session.start, session.closed = threading.Condition(), bytearray(), 0, False
        session.readers, session.read_at, session.active_at = 0, 0, 0
        session.channel, session.transport = unittest.mock.Mock(), unittest.mock.Mock()
        session.channel.recv.side_effect = [b"a" * brain_terminal.BUFFER, b"end", b""]
        session._pump()
        self.assertEqual((len(session.data), session.start), (brain_terminal.BUFFER, 3))
        got = []
        session.read(0, got.append)
        self.assertTrue(b"".join(got).endswith(b"aend"))

    def test_switched_off(self):
        with patch.dict(os.environ, {"MATRIX_TERMINAL": "off"}):
            self.assertEqual(self.call("/api/terminal/servers", "owner")[0], 404)
            self.assertFalse(self.call("/api/session", "owner")[1]["terminal"])


class FakeLab(BaseHTTPRequestHandler):
    """The shell routes of MatrixLab; repeats what it receives."""
    protocol_version = "HTTP/1.1"
    KEY, state = "k" * 40, {}

    def log_message(self, *_):
        pass

    def answer(self, status, body, **headers):
        self.send_response(status)
        for name, value in {"Content-Length": len(body), **headers}.items():
            self.send_header(name.replace("_", "-"), str(value))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        after = int(self.path.split("after=")[1].split("&")[0])
        for _ in range(20):
            if self.state["closed"] or len(self.state["out"]) > after:
                break
            time.sleep(0.02)
        data = self.state["out"][after:]
        if self.state["closed"] and not data:
            return self.answer(410, b"{}")
        return self.answer(200, data, X_Position=after)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.headers["Authorization"] != "Bearer " + self.KEY:
            return self.answer(401, b"{}")
        self.state["calls"].append((self.path, body))
        if self.path == "/shell":
            self.state.update(out=b"lab$ ", closed=False)
            return self.answer(200, b'{"id":"abc"}')
        if self.path.endswith("/input"):
            self.state["out"] += b"<" + body["data"].encode() + b">"
        if self.path.endswith("/close"):
            self.state["closed"] = True
        return self.answer(200, b"{}")


class SandboxTest(unittest.TestCase):
    call, tearDown, read = gateway.BrainTest.call, gateway.BrainTest.tearDown, TerminalTest.read

    def setUp(self):
        gateway.BrainTest.setUp(self)
        FakeLab.state.clear()
        FakeLab.state["calls"] = []
        self.lab = ThreadingHTTPServer(("127.0.0.1", 0), FakeLab)
        threading.Thread(target=self.lab.serve_forever, daemon=True).start()
        self.addCleanup(self.lab.server_close)
        self.addCleanup(self.lab.shutdown)
        self.env(MATRIXLAB_URL=f"http://127.0.0.1:{self.lab.server_port}", MATRIX_LAB_KEY=FakeLab.KEY)

    def env(self, **values):
        env = patch.dict(os.environ, values)
        env.start()
        self.addCleanup(env.stop)

    def open(self, actor="owner"):
        return self.call("/api/terminal/open", actor, {
            "server": "matrixlab", "key": "", "password": "", "passphrase": "", "cols": 90, "rows": 30})

    def test_from_open_to_close(self):
        listed = self.call("/api/terminal/servers", "owner")[1]
        self.assertEqual(listed["sandbox"]["name"], "MatrixLab sandbox")
        self.assertNotIn(FakeLab.KEY, json.dumps(listed))
        code, out = self.open()
        self.assertEqual(code, 200, out)
        sid = out["id"]
        self.assertEqual(self.read(sid, until=b"$ "), b"lab$ ")
        self.assertEqual(self.call(f"/api/terminal/{sid}/input", "owner", {"data": "h\u00e9"})[0], 200)
        self.assertEqual(self.read(sid, after=5), "<h\u00e9>".encode())
        self.assertEqual(self.call(f"/api/terminal/{sid}/resize", "owner", {"cols": 100, "rows": 40})[0], 200)
        self.assertEqual(self.call(f"/api/terminal/{sid}/close", "owner", {})[0], 200)
        self.assertEqual(self.call(f"/api/terminal/{sid}/input", "owner", {"data": "x"})[0], 410)
        self.assertEqual([c for c in FakeLab.state["calls"] if not c[0].endswith("input")],
                         [("/shell", {"cols": 90, "rows": 30}), ("/shell/abc/resize", {"cols": 100, "rows": 40}),
                          ("/shell/abc/close", {})])

    def test_operators_only(self):
        for actor, code in ((None, 401), ("claude-code", 403), ("dot", 403)):
            self.assertEqual(self.open(actor)[0], code)
        self.assertEqual(FakeLab.state["calls"], [])

    def test_clear_messages(self):
        self.env(MATRIX_LAB_KEY="wrong")
        code, out = self.open()
        self.assertEqual(code, 502)
        self.assertIn("MATRIX_LAB_KEY", out["message"])
        self.env(MATRIX_LAB_KEY="")
        self.assertIsNone(self.call("/api/terminal/servers", "owner")[1]["sandbox"])
        self.assertEqual(self.open()[0], 404)
        self.env(MATRIX_LAB_KEY="k", MATRIXLAB_URL="http://127.0.0.1:9")
        code, out = self.open()
        self.assertEqual(code, 503)
        self.assertIn("asleep", out["message"])


class ChatTest(unittest.TestCase):
    call = gateway.BrainTest.call

    def setUp(self):
        gateway.BrainTest.setUp(self)
        self.asked, test = [], self
        self.status = 200

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                test.asked.append((json.loads(self.rfile.read(int(self.headers["Content-Length"])))["query"], dict(self.headers)))
                body = json.dumps({"answer": f"answer {len(test.asked)}"}).encode()
                self.send_response(test.status)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        env = patch.dict(os.environ, {"MATRIX_AI_URL": f"http://127.0.0.1:{srv.server_address[1]}"})
        env.start()
        self.addCleanup(env.stop)

    tearDown = gateway.BrainTest.tearDown

    def test_history_and_context(self):
        code, first = self.call("/api/chat", "owner", {"chat": "", "message": "My server is kiwi"})
        self.assertEqual((code, first["answer"]), (200, "answer 1"))
        self.call("/api/chat", "owner", {"chat": first["chat"], "message": "What is it called?"})
        self.assertIn("User: My server is kiwi\nAssistant: answer 1", self.asked[1][0])
        self.assertTrue(self.asked[1][0].endswith("What is it called?"))
        self.assertFalse({"x-matrix-token", "authorization"} & {k.lower() for k in self.asked[0][1]})
        self.assertEqual([c["title"] for c in self.call("/api/chat", "owner")[1]["chats"]], ["My server is kiwi"])
        self.assertEqual(len(self.call("/api/chat/" + first["chat"], "owner")[1]["messages"]), 4)

    def test_chats_are_private(self):
        chat = self.call("/api/chat", "owner", {"chat": "", "message": "hello"})[1]["chat"]
        self.assertEqual(self.call("/api/chat")[0], 401)
        self.assertEqual(self.call("/api/chat", "dot")[1], {"chats": []})
        self.assertEqual(self.call("/api/chat/" + chat, "dot")[0], 404)
        self.assertEqual(self.call("/api/chat", "dot", {"chat": chat, "message": "x"})[0], 404)
        self.assertEqual(self.call(f"/api/chat/{chat}/remove", "dot", {})[0], 404)
        self.assertEqual(self.call(f"/api/chat/{chat}/remove", "owner", {})[0], 200)
        self.assertEqual(self.call("/api/chat", "owner")[1], {"chats": []})

    def test_a_failed_answer_saves_nothing(self):
        self.status = 429
        code, out = self.call("/api/chat", "owner", {"chat": "", "message": "hello"})
        self.assertEqual(code, 502)
        self.assertIn("busy", out["message"])
        self.assertEqual(self.call("/api/chat", "owner")[1], {"chats": []})

    def test_long_conversations_fit(self):
        history = [{"role": "user", "content": "x" * 3000}, {"role": "assistant", "content": "y" * 3000}] * 5
        text = brain_chat.with_history(history, "z" * brain_chat.MAX_MESSAGE)
        self.assertLessEqual(len(text), brain_chat.MAX_QUESTION)
        self.assertTrue(text.endswith("z" * brain_chat.MAX_MESSAGE))


class StaticTest(unittest.TestCase):
    setUp = gateway.BrainTest.setUp
    tearDown = gateway.BrainTest.tearDown

    def test_only_the_listed_files(self):
        with urlopen(self.url + "/static/xterm.js", timeout=3) as resp:
            self.assertIn("javascript", resp.headers["Content-Type"])
        for path in ("/static/../brain_server.py", "/static/%2e%2e/brain_server.py", "/static/", "/static/nothing"):
            with self.assertRaises(HTTPError):
                urlopen(self.url + path, timeout=3)

    def test_inline_script_is_pinned(self):
        with urlopen(self.url + "/", timeout=3) as resp:
            policy = resp.headers["Content-Security-Policy"]
        script = policy.split("script-src", 1)[1].split(";")[0]
        self.assertIn("'sha256-", script)
        self.assertNotIn("unsafe-inline", script)
