"""A remembered browser opens the dashboard again, and nothing else does."""
import json
import threading
from http.client import HTTPConnection

import pytest

from matrix_os import brain_sessions
from matrix_os.brain_server import Identities, Ledger, make_server

KEY = "o" * 40
SPEC = {"owner": {"role": "operator", "token": KEY}, "eng": {"role": "engineer", "token": "e" * 40}}
JSON = {"Content-Type": "application/json"}


class Gateway:
    def __init__(self, path, spec=SPEC):
        ids = Identities(json.dumps(spec))
        self.server = make_server(ids, Ledger(path, ids), port=0)
        self.people = ids.people
        threading.Thread(target=self.server.serve_forever, args=(.02,), daemon=True).start()

    def call(self, path, body=None, **headers):
        client = HTTPConnection(*self.server.server_address, timeout=5)
        client.request("POST" if body is not None else "GET", path, None if body is None else json.dumps(body),
                       {**JSON, **{k.replace("_", "-"): v for k, v in headers.items()}})
        reply = client.getresponse()
        data = json.loads(reply.read())
        client.close()
        return reply.status, data, reply.getheader("Set-Cookie")

    def remember(self, keep=True, key=KEY):
        status, _data, cookie = self.call("/api/device/remember", {"keep": keep}, X_Matrix_Token=key)
        assert status == 200
        return cookie

    def open(self, cookie):
        return self.call("/api/device/open", {}, Cookie=cookie.split(";")[0])[1]["session"]

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def start(tmp_path, monkeypatch):
    monkeypatch.delenv("MATRIX_ADMIN_PASSWORD_HASH", raising=False)
    made = []

    def start(**kwargs):
        made.append(Gateway(tmp_path / "test.sqlite3", **kwargs))
        return made[-1]
    yield start
    for gateway in made:
        gateway.close()


def test_cookie_is_locked_down_and_survives_a_restart(start):
    first = start()
    cookie = first.remember()
    for part in ("__Host-matrix_device=", "Path=/", "Secure", "HttpOnly", "SameSite=None", "Partitioned", "Max-Age=2592000"):
        assert part in cookie
    assert "Max-Age" not in first.remember(keep=False)   # ends with the browser
    assert KEY not in cookie
    session = start().open(cookie)   # another process, the same database
    assert session
    status, me, _ = first.call("/api/session", X_Matrix_Session=first.open(cookie))
    assert status == 200 and me["name"] == "owner"


def test_the_cookie_alone_is_not_a_login(start):
    gateway = start()
    cookie = gateway.remember().split(";")[0]
    value = cookie.split("=")[1]
    for headers in ({"Cookie": cookie}, {"X_Matrix_Session": value}, {"X_Matrix_Token": value}):
        assert gateway.call("/api/session", **headers)[0] == 401
        assert gateway.call("/v1/tasks", **headers)[0] == 401
    assert gateway.call("/api/device/open", {}, Cookie=cookie, Sec_Fetch_Site="cross-site")[0] == 403
    assert gateway.call("/api/device/open", {}, Cookie=cookie, Content_Type="text/plain")[0] == 415
    assert gateway.call("/api/device/remember", {"keep": True}, Cookie=cookie)[0] == 401
    for bad in ("", "x", "A" * 43):
        assert gateway.open("__Host-matrix_device=" + bad) is None
    session = gateway.open(cookie)   # it never reaches what needs the key or a confirmation
    assert gateway.call("/api/connectors/access", {}, X_Matrix_Session=session)[0] == 428
    assert gateway.call("/mcp", {}, X_Matrix_Session=session)[0] == 403


def test_sign_out_here_and_everywhere(start):
    gateway = start()
    one, two, other = gateway.remember(), gateway.remember(), gateway.remember(key="e" * 40)
    _s, _d, cleared = gateway.call("/api/device/forget", {"everywhere": False}, Cookie=one.split(";")[0])
    assert "Max-Age=0" in cleared
    assert gateway.open(one) is None
    session = gateway.open(two)
    assert gateway.call("/api/device/forget", {"everywhere": True})[0] == 401
    assert gateway.call("/api/device/forget", {"everywhere": True}, X_Matrix_Session=session)[0] == 200
    assert gateway.open(two) is None and gateway.call("/api/session", X_Matrix_Session=session)[0] == 401
    assert gateway.open(other)   # somebody else stays signed in


def test_a_new_key_or_password_ends_it(start, monkeypatch):
    cookie = start().remember()
    changed = {**SPEC, "owner": {"role": "operator", "token": "n" * 40}}
    assert start(spec=changed).open(cookie) is None
    gateway = start()
    cookie = gateway.remember()
    monkeypatch.setenv("MATRIX_ADMIN_PASSWORD_HASH", "another")
    assert gateway.open(cookie) is None


@pytest.mark.parametrize("keep,unused,total", [(True, 7, 30), (False, .5, 1)])
def test_it_ends_by_itself(tmp_path, keep, unused, total):
    ids, now, day = Identities(json.dumps(SPEC)), [1000.0], 86400
    store = brain_sessions.Devices(Ledger(tmp_path / "d.sqlite3", ids).connection, ids.proof, lambda: now[0])
    value = store.add("owner", keep)
    now[0] += unused * day - 1
    assert store.open(value) == "owner"
    now[0] += unused * day
    assert store.open(value) is None
    value, begin = store.add("owner", keep), now[0]
    while now[0] < begin + total * day - 1:
        assert store.open(value) == "owner"
        now[0] += unused * day / 2
    assert store.open(value) is None


def test_only_the_newest_devices_are_kept(tmp_path, monkeypatch):
    monkeypatch.setattr(brain_sessions, "MAX_DEVICES", 2)
    ids, now = Identities(json.dumps(SPEC)), [1000.0]
    store = brain_sessions.Devices(Ledger(tmp_path / "d.sqlite3", ids).connection, ids.proof, lambda: now[0])
    values = []
    for _ in range(3):
        now[0] += 1
        values.append(store.add("owner", True))
    assert [store.open(v) for v in values] == [None, "owner", "owner"]
