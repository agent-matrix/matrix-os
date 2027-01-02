"""SSH terminal for the dashboard: Paramiko on this side, xterm.js in the page.

Keys and passwords are used for one connection and never stored: a stolen
dashboard token alone therefore opens no server. A server's host key is shown
to the operator once, saved with the server, and must match ever after.

The page reads a session's output with a streaming GET and sends keystrokes
with POST, so the ordinary token header protects every call. A stream ends
after a while and the page continues from its last byte, which survives
proxies that cut long requests.
"""
from __future__ import annotations

import base64
import hashlib
import io
import ipaddress
import os
import secrets
import socket
import subprocess
import tempfile
import threading
import time
from pathlib import Path

try:
    import paramiko
except ImportError:  # the gateway also runs without the terminal extra
    paramiko = None

MAX_SESSIONS = 5             # a browser without HTTP/2 allows six requests at once
BUFFER = 256 * 1024          # output kept for a page that reconnects
STREAM_SECONDS = 50
ABANDONED_SECONDS = 120      # no page is reading: close the session
IDLE_SECONDS = 1800          # nothing typed and nothing printed
CONNECT_SECONDS = 12
MAX_KEY = 16_384
SPACE_PORTS = (80, 443, 8080)


class TerminalError(Exception):
    """A message for the operator; never contains a credential."""

    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def available():
    return paramiko is not None and os.getenv("MATRIX_TERMINAL", "on").lower() not in ("off", "0", "false")


def check_port(port):
    if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
        raise TerminalError("The port must be a number from 1 to 65535.")
    if os.getenv("SPACE_ID") and port not in SPACE_PORTS:
        raise TerminalError(f"Hugging Face blocks port {port} from a Space. Only 80, 443 and 8080 work, "
                            "so the server must also accept SSH on one of those.")


def resolve(host, port):
    """One address to connect to. Local and private networks are refused on a
    Space, where they would reach Hugging Face's own machines."""
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        raise TerminalError("The server's name could not be found.") from None
    local_ok = not os.getenv("SPACE_ID") and os.getenv("MATRIX_TERMINAL_ALLOW_LOCAL") == "1"
    for family, _type, _proto, _name, addr in infos:
        if local_ok or ipaddress.ip_address(addr[0].split("%")[0]).is_global:
            return family, addr
    raise TerminalError("Local and private addresses can't be used here.")


def fingerprint(key):
    return "SHA256:" + base64.b64encode(hashlib.sha256(key.asbytes()).digest()).decode().rstrip("=")


def _transport(host, port):
    check_port(port)
    family, addr = resolve(host, port)
    sock = socket.socket(family, socket.SOCK_STREAM)
    sock.settimeout(CONNECT_SECONDS)
    transport = None
    try:
        sock.connect(addr)
        transport = paramiko.Transport(sock)
        transport.banner_timeout = transport.handshake_timeout = CONNECT_SECONDS
        transport.start_client(timeout=CONNECT_SECONDS)
        return transport
    except (OSError, EOFError, paramiko.SSHException):
        (transport or sock).close()
        raise TerminalError(f"No SSH answer from {host} on port {port}. Check the address, the port "
                            "and the server's firewall.", 502) from None


def host_key(host, port):
    transport = _transport(host, port)
    try:
        key = transport.get_remote_server_key()
        return {"fingerprint": fingerprint(key), "type": key.get_name()}
    finally:
        transport.close()


def load_key(text, passphrase=""):
    """A private key from OpenSSH, PEM or PuTTY (.ppk) text."""
    if len(text) > MAX_KEY:
        raise TerminalError("That file is too large to be a private key.")
    if text.lstrip().startswith("PuTTY-User-Key-File-"):
        text = _from_ppk(text, passphrase)
        passphrase = ""
    if "PRIVATE KEY" not in text:
        raise TerminalError("That file is not a private key. Choose the .ppk or OpenSSH key file.")
    for kind in (paramiko.Ed25519Key, paramiko.ECDSAKey, paramiko.RSAKey):
        try:
            return kind.from_private_key(io.StringIO(text), password=passphrase or None)
        except paramiko.PasswordRequiredException:
            raise TerminalError("This key has a passphrase. Enter it and try again.") from None
        except Exception:  # not this kind, or a wrong passphrase
            continue
    raise TerminalError("The key could not be read. Check the file and its passphrase.")


def _from_ppk(text, passphrase):
    encrypted = "\nEncryption: none" not in text.replace("\r\n", "\n")
    if encrypted and not passphrase:
        raise TerminalError("This key has a passphrase. Enter it and try again.")
    memory = "/dev/shm" if os.access("/dev/shm", os.W_OK) else None   # keep it off the disk
    with tempfile.TemporaryDirectory(dir=memory) as folder:           # readable by this user only
        source, secret, out = (Path(folder) / n for n in ("in.ppk", "pass", "out"))
        source.write_text(text)
        secret.write_text(passphrase)
        try:
            done = subprocess.run(["puttygen", str(source), "-O", "private-openssh-new", "-o", str(out),
                                   "--old-passphrase", str(secret),
                                   "--new-passphrase", os.devnull],   # else the copy stays encrypted
                                  stdin=subprocess.DEVNULL, capture_output=True, timeout=20)
        except FileNotFoundError:
            raise TerminalError("PuTTY keys need the putty-tools package on this server.", 503) from None
        except subprocess.TimeoutExpired:
            raise TerminalError("The key could not be read in time.") from None
        if done.returncode or not out.exists():
            raise TerminalError("The key could not be read. Check the file and its passphrase.")
        return out.read_text()


def sign_in(server, key="", password="", passphrase=""):
    """An authenticated connection to a saved server. The identity is checked before any credential is sent."""
    if not key and not password:
        raise TerminalError("Choose a key file or enter a password.")
    pkey = load_key(key, passphrase) if key else None
    transport = _transport(server["host"], server["port"])
    try:
        # before any credential is sent
        if fingerprint(transport.get_remote_server_key()) != server["fingerprint"]:
            raise TerminalError("Stopped: this server's identity has changed since you saved it. If you "
                                "reinstalled the server, remove it here and add it again.", 409)
        try:
            if pkey is not None:
                left = transport.auth_publickey(server["username"], pkey)
                if left and password:   # the server asks for both
                    transport.auth_password(server["username"], password)
            else:
                transport.auth_password(server["username"], password)
        except paramiko.SSHException:
            raise TerminalError("The server refused the sign-in. Check the user name and the key.") from None
        if not transport.is_authenticated():
            raise TerminalError("The server refused the sign-in. Check the user name and the key.")
        transport.set_keepalive(30)
        return transport
    except TerminalError:
        transport.close()
        raise
    except (OSError, EOFError, paramiko.SSHException):
        transport.close()
        raise TerminalError("The server closed the connection.", 502) from None


class Session:
    def __init__(self, owner, transport, channel):
        self.id = secrets.token_urlsafe(18)
        self.owner, self.transport, self.channel = owner, transport, channel
        self.changed = threading.Condition()
        self.data, self.start, self.closed = bytearray(), 0, False
        self.readers = 0
        self.read_at = self.active_at = time.monotonic()
        threading.Thread(target=self._pump, daemon=True).start()

    def _pump(self):
        self.channel.settimeout(5)
        while True:
            try:
                chunk = self.channel.recv(32_768)
            except socket.timeout:
                now = time.monotonic()
                if (not self.readers and now - self.read_at > ABANDONED_SECONDS) or now - self.active_at > IDLE_SECONDS:
                    break
                continue
            except Exception:
                break
            if not chunk:
                break
            with self.changed:
                self.active_at = time.monotonic()
                self.data += chunk
                extra = len(self.data) - BUFFER
                if extra > 0:
                    del self.data[:extra]
                    self.start += extra
                self.changed.notify_all()
        self.close()

    def close(self):
        with self.changed:
            # Logout, the output pump and an explicit close can race. Only
            # one of them may tear down the SSH transport or MatrixLab shell.
            if self.closed:
                return
            self.closed = True
            self.changed.notify_all()
        self.transport.close()

    def read(self, position, write):
        """Send everything from `position` on, for at most STREAM_SECONDS."""
        end = time.monotonic() + STREAM_SECONDS
        with self.changed:
            self.readers += 1
        try:
            while True:
                with self.changed:
                    position = max(position, self.start)
                    while position >= self.start + len(self.data) and not self.closed and time.monotonic() < end:
                        self.changed.wait(1)
                    chunk = bytes(self.data[position - self.start:])
                    finished = self.closed or time.monotonic() >= end
                if chunk:
                    write(chunk)
                    position += len(chunk)
                elif finished:
                    return
        finally:
            with self.changed:
                self.readers -= 1
                self.read_at = time.monotonic()

    def send(self, text):
        self.active_at = time.monotonic()
        try:
            self.channel.sendall(text.encode())
        except (OSError, EOFError, paramiko.SSHException):
            raise TerminalError("The connection is closed.", 410) from None

    def resize(self, cols, rows):
        try:
            self.channel.resize_pty(width=cols, height=rows)
        except (OSError, EOFError, paramiko.SSHException):
            raise TerminalError("The connection is closed.", 410) from None


class Terminals:
    def __init__(self):
        self.lock = threading.Lock()
        self.sessions = {}

    def _room(self):
        with self.lock:
            self.sessions = {k: s for k, s in self.sessions.items() if not s.closed}
            if len(self.sessions) >= MAX_SESSIONS:
                raise TerminalError(f"{MAX_SESSIONS} terminals are open already. Disconnect one first.", 409)

    def carry(self, owner, make_channel):
        """A session over something other than SSH, such as the MatrixLab sandbox."""
        self._room()
        channel = make_channel()
        session = Session(owner, channel, channel)
        with self.lock:
            self.sessions[session.id] = session
        return session

    def open(self, owner, server, key="", password="", passphrase="", cols=80, rows=24):
        self._room()
        transport = sign_in(server, key, password, passphrase)
        try:
            channel = transport.open_session(timeout=CONNECT_SECONDS)
            channel.get_pty(term="xterm-256color", width=cols, height=rows)
            channel.invoke_shell()
        except (OSError, EOFError, paramiko.SSHException):
            transport.close()
            raise TerminalError("The server closed the connection.", 502) from None
        session = Session(owner, transport, channel)
        with self.lock:
            self.sessions[session.id] = session
        return session

    def disconnect(self, owner):
        """Detach this login's terminals immediately. Network teardown can block."""
        with self.lock:
            owned = [s for s in self.sessions.values() if s.owner == owner]
            for session in owned:
                del self.sessions[session.id]
        for session in owned:
            threading.Thread(target=session.close, daemon=True).start()

    def get(self, owner, session_id):
        with self.lock:
            session = self.sessions.get(session_id)
        if session is None or session.owner != owner:
            raise TerminalError("This terminal is closed.", 410)
        return session
