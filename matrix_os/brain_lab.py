"""The MatrixLab sandbox as a ready-made entry of the Terminal.

It needs no key file: the Space's own MATRIX_LAB_KEY opens a temporary shell in
the private MatrixLab Space, never on one of the operator's servers. This looks
like a Paramiko channel, so brain_terminal.Session can carry it unchanged.
"""
from __future__ import annotations

import http.client
import json
import os
import socket
import threading
from urllib.parse import urlsplit

from . import brain_terminal

ID = "matrixlab"
URL = "https://ruslanmv-matrixlab.hf.space"
SECONDS = 25
ASLEEP = "MatrixLab didn't answer. If it was asleep, it is starting now: try again in a minute."


def key():
    return os.getenv("MATRIX_LAB_KEY", "").strip()


def entry():
    """What the Terminal lists, or None when the key isn't set."""
    return {"id": ID, "name": "MatrixLab sandbox", "sandbox": True} if key() else None


class _Line:
    """One kept-open connection. Used by one thread at a time."""

    def __init__(self):
        self.lock, self.link = threading.Lock(), None

    def call(self, method, path, body=None):
        base = urlsplit(os.getenv("MATRIXLAB_URL", "").strip() or URL)
        if base.scheme != "https" and base.hostname not in ("127.0.0.1", "localhost"):
            raise brain_terminal.TerminalError("MATRIXLAB_URL must start with https://", 503)
        kind = http.client.HTTPSConnection if base.scheme == "https" else http.client.HTTPConnection
        headers = {"Authorization": f"Bearer {key()}", "User-Agent": "matrix-os-dashboard/1.0"}
        data = None
        if body is not None:
            data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
        with self.lock:
            fresh = self.link is None
            while True:
                if self.link is None:
                    self.link = kind(base.hostname, base.port, timeout=SECONDS)
                try:
                    self.link.request(method, path, body=data, headers=headers)
                    answer = self.link.getresponse()
                    return answer.status, dict(answer.getheaders()), answer.read()
                except http.client.RemoteDisconnected:
                    # an idle connection was closed before it took the request
                    self.link.close()
                    self.link = None
                    if fresh:
                        raise
                    fresh = True
                except (OSError, http.client.HTTPException):
                    self.link.close()
                    self.link = None
                    raise

    def close(self):
        with self.lock:
            if self.link:
                self.link.close()
                self.link = None


class Channel:
    def __init__(self, cols, rows):
        self.reading, self.writing, self.position, self.closed = _Line(), _Line(), 0, False
        try:
            status, _headers, body = self.writing.call("POST", "/shell", {"cols": cols, "rows": rows})
            answer = json.loads(body)
        except (OSError, http.client.HTTPException, ValueError):
            raise brain_terminal.TerminalError(ASLEEP, 503) from None
        if status == 401:
            raise brain_terminal.TerminalError("MatrixLab refused the key. MATRIX_LAB_KEY must be the same in "
                                               "both Spaces, Matrix OS and MatrixLab.", 502)
        if status == 429:
            raise brain_terminal.TerminalError("MatrixLab has too many shells open. Disconnect one first.", 409)
        if status != 200 or not isinstance(answer, dict) or not isinstance(answer.get("id"), str):
            raise brain_terminal.TerminalError(ASLEEP, 503)
        self.path = "/shell/" + answer["id"]

    def settimeout(self, _seconds):
        """The sandbox itself answers within a few seconds, also without output."""

    def recv(self, _size):
        for last in (False, True):
            try:
                status, headers, body = self.reading.call("GET", f"{self.path}/output?after={self.position}&wait=4")
                break
            except (OSError, http.client.HTTPException):
                if last:
                    raise
        if status == 410:
            return b""
        if status != 200:
            raise OSError("MatrixLab stopped answering")
        if not body:
            raise socket.timeout
        self.position = int({k.lower(): v for k, v in headers.items()}["x-position"]) + len(body)
        return body

    def _post(self, what, body):
        if self.closed:
            raise OSError("closed")
        try:
            status = self.writing.call("POST", f"{self.path}/{what}", body)[0]
        except http.client.HTTPException as exc:
            raise OSError("MatrixLab stopped answering") from exc
        if status != 200:
            raise OSError("closed")

    def sendall(self, data):
        self._post("input", {"data": data.decode()})

    def resize_pty(self, width, height):
        self._post("resize", {"cols": width, "rows": height})

    def close(self):
        """Also the 'transport' of this session."""
        try:
            self._post("close", {})
        except OSError:
            pass
        self.closed = True
        self.writing.close()   # the reading side belongs to the pump, which ends by itself
