"""Loopback only. No external accounts, terminal servers or Space secrets."""
import json
import threading
from http.client import HTTPConnection

import pytest
from nacl.pwhash import argon2id

from matrix_os import brain_server, brain_sessions
from matrix_os.brain_server import Identities, Ledger, make_server

PASSWORD = "a temporary passphrase for local tests"
EMAIL = "admin@example.invalid"
CREDENTIALS = {"email": EMAIL, "password": PASSWORD}
KEY = "o" * 40
KEY_AUTH = {"X-Matrix-Token": KEY}
HF = {"Authorization": "Bearer platform-placeholder"}


@pytest.fixture(scope="module")
def encoded():
    return argon2id.str(PASSWORD.encode()).decode()


@pytest.fixture
def clock(monkeypatch):
    now = [0]
    monkeypatch.setattr(brain_server, "DashboardSessions",
                        lambda close: brain_sessions.DashboardSessions(close, lambda: now[0]))
    return now


@pytest.fixture
def gateway(tmp_path, monkeypatch, encoded, request, clock):
    spec = {"owner": {"role": "operator", "token": KEY},
            "eng": {"role": "engineer", "token": "e" * 40},
            "qa": {"role": "verifier", "token": "q" * 40}}
    monkeypatch.setenv("MATRIX_BRAIN_IDENTITIES", json.dumps(spec))
    monkeypatch.setenv("MATRIX_ADMIN_IDENTITY", getattr(request, "param", "owner"))
    monkeypatch.setenv("MATRIX_ADMIN_EMAIL", EMAIL)
    monkeypatch.setenv("MATRIX_ADMIN_PASSWORD_HASH", encoded)
    monkeypatch.setenv("HF_READ_TOKEN", "hf_" + "t" * 32)
    ids = Identities(json.dumps(spec))
    ledger = Ledger(tmp_path / "test.sqlite3", ids)
    server = make_server(ids, ledger, port=0)
    thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
    thread.start()

    def call(path, body=None, headers=None):
        client = HTTPConnection(*server.server_address, timeout=5)
        try:
            client.request("POST" if body is not None else "GET", path,
                           None if body is None else json.dumps(body),
                           {"Content-Type": "application/json", **(headers or {})})
            resp = client.getresponse()
            assert resp.getheader("Cache-Control") == "no-store"
            assert resp.getheader("Set-Cookie") is None
            raw = resp.read().decode()
            assert PASSWORD not in raw and EMAIL not in raw and encoded not in raw and KEY not in raw
            data = raw if resp.getheader("Content-Type").startswith("text/html") else json.loads(raw)
            return resp.status, data
        finally:
            client.close()

    try:
        yield call
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


def login(call):
    status, data = call("/api/login", CREDENTIALS, HF)
    assert status == 200 and set(data) == {"session"}
    return {"X-Matrix-Session": data["session"]}


def test_key_and_password_reach_same_workspace(gateway):
    assert 'data-password="true"' in gateway("/")[1]
    auth = login(gateway)
    status, me = gateway("/api/session", headers={**auth, **HF})
    assert status == 200 and me["name"] == "owner" and me["role"] == "operator"
    assert gateway("/api/session", headers=KEY_AUTH) == (200, me)
    task = {"id": "sample", "event_id": "start", "goal": "test the dashboard",
            "target": "example/demo", "engineer": "eng", "verifier": "qa"}
    assert gateway("/v1/tasks", task, auth)[0] == 200
    assert gateway("/v1/tasks", headers=KEY_AUTH)[1]["tasks"][0]["id"] == "sample"
    assert gateway("/api/task-activity", headers=auth)[1]["items"][0]["actor"] == "owner"
    assert gateway("/api/chat", headers=auth) == (200, {"chats": []})
    assert gateway("/api/connectors/access", {}, auth)[0] == 428
    assert gateway("/api/confirm", {"secret": "not the password"}, auth)[0] == 403
    assert gateway("/api/confirm", {"secret": PASSWORD}, auth)[0] == 200
    assert gateway("/api/connectors/access", {}, auth)[0] == 200
    assert gateway("/api/connectors/access", {}, KEY_AUTH)[0] == 200
    assert gateway("/mcp", {}, auth)[0] == 403
    assert gateway("/api/run", {}, auth)[0] == 404


@pytest.mark.parametrize("gateway", ["eng", "unknown"], indirect=True)
def test_disabled_or_wrong_role_still_allows_keys(gateway):
    assert 'data-password="false"' in gateway("/")[1]
    assert gateway("/api/login", CREDENTIALS)[0] == 404
    assert gateway("/api/session", headers=KEY_AUTH)[0] == 200


def test_revoke_one_login_and_reject_ambiguous_credentials(gateway):
    first, second = login(gateway), login(gateway)
    assert first != second
    token = first["X-Matrix-Session"]
    for headers in ({"X-Matrix-Token": token}, {"Authorization": "Bearer " + token},
                    {**first, **KEY_AUTH}, {"X-Matrix-Session": KEY, "Authorization": "Bearer " + KEY}):
        assert gateway("/api/session", headers=headers)[0] == 401
    assert gateway("/api/logout", {}, first)[0] == 200
    assert gateway("/v1/tasks", headers=first)[0] == 401
    assert gateway("/api/session", headers=second)[0] == 200
    assert gateway("/api/session", headers=KEY_AUTH)[0] == 200


def test_reject_cross_site_login_and_throttle_wrong_guesses(gateway):
    assert gateway("/api/login")[0] == 405
    assert gateway("/api/login?x=1", CREDENTIALS)[0] == 403
    assert gateway("/api/login", CREDENTIALS, {"Sec-Fetch-Site": "cross-site"})[0] == 403
    assert gateway("/api/login", CREDENTIALS, {"Content-Type": "text/plain"})[0] == 415
    assert gateway("/api/login", {**CREDENTIALS, "role": "operator"})[0] == 400
    errors = [gateway("/api/login", {**CREDENTIALS, "email": "other@example.invalid"})]
    for _ in range(4):
        errors.append(gateway("/api/login", {**CREDENTIALS, "password": PASSWORD + "!"}))
    assert all(err == errors[0] and err[0] == 401 for err in errors)
    assert gateway("/api/login", CREDENTIALS)[0] == 429
    assert gateway("/api/session", headers=KEY_AUTH)[0] == 200


def test_polling_never_extends_idle_deadline(clock, gateway):
    idle, active = login(gateway), login(gateway)
    clock[0] = brain_sessions.IDLE_SECONDS - 1
    assert gateway("/api/session", headers=idle)[0] == 200
    assert gateway("/api/session", headers={**active, "X-Matrix-Activity": "1"})[0] == 200
    clock[0] += 1
    assert gateway("/api/session", headers=idle)[0] == 401
    assert gateway("/api/session", headers=active)[0] == 200
    assert gateway("/api/session", headers=KEY_AUTH)[0] == 200


def test_a_remembered_browser_is_not_idle_after_minutes():
    now = [0]
    store = brain_sessions.DashboardSessions(lambda _key: None, lambda: now[0])
    key = store.digest(store.issue(("owner", "operator")))
    store.extend(key)
    now[0] = brain_sessions.LIFETIME_SECONDS - 1
    assert store.resolve(key)
    now[0] += 1
    assert store.resolve(key) is None


def test_activity_and_absolute_deadlines():
    now, disconnected = [0], []
    store = brain_sessions.DashboardSessions(disconnected.append, lambda: now[0])
    actor = ("owner", "operator")
    one, two = [store.digest(store.issue(actor)) for _ in range(2)]
    now[0] = brain_sessions.IDLE_SECONDS - 1
    assert store.resolve(one) == store.resolve(two, activity=True) == actor
    now[0] += 1
    store.sweep()
    assert disconnected == [one] and store.resolve(one, activity=True) is None
    while now[0] < brain_sessions.LIFETIME_SECONDS:
        assert store.resolve(two, activity=True) == actor
        now[0] += 60
    assert store.resolve(two, activity=True) is None
    assert disconnected == [one, two]


def test_bounded_sessions_and_shutdown(monkeypatch):
    monkeypatch.setattr(brain_sessions, "MAX_LOGINS", 2)
    disconnected = []
    store = brain_sessions.DashboardSessions(disconnected.append)
    keys = [store.digest(store.issue(("owner", "operator"))) for _ in range(3)]
    assert disconnected == keys[:1]
    store.sweep(shutdown=True)
    assert disconnected == keys


@pytest.mark.parametrize("expire", [False, True])
def test_terminal_is_tied_to_its_login(gateway, monkeypatch, clock, expire):
    closed = threading.Event()

    class Channel:
        def settimeout(self, seconds):
            pass

        def recv(self, size):
            closed.wait(5)
            return b""

        def close(self):
            closed.set()

    monkeypatch.setattr(brain_server.brain_lab, "entry", lambda: {"sandbox": True})
    monkeypatch.setattr(brain_server.brain_lab, "Channel", lambda *_: Channel())
    monkeypatch.setattr(brain_server.brain_terminal, "available", lambda: True)
    first, other = login(gateway), login(gateway)
    body = {"server": "matrixlab", "key": "", "password": "", "passphrase": "", "cols": 80, "rows": 24}
    code, data = gateway("/api/terminal/open", body, first)
    assert code == 200
    path = "/api/terminal/" + data["id"] + "/close"
    assert gateway(path, {}, other)[0] == 410
    assert gateway(path, {}, KEY_AUTH)[0] == 410
    assert not closed.is_set()
    if expire:
        # No new browser request to trigger expiry. The gateway must still
        # disconnect a running shell even if its tab has vanished.
        clock[0] += brain_sessions.IDLE_SECONDS
    else:
        assert gateway("/api/logout", {}, first)[0] == 200
    assert closed.wait(1)
    assert gateway(path, {}, first)[0] == 401


def test_terminal_close_is_idempotent():
    # The output pump, logout and the browser close request can all finish
    # the same terminal. The transport must receive just one close.
    class Transport:
        def __init__(self):
            self.closed = threading.Event()
            self.calls = 0

        def settimeout(self, seconds):
            pass

        def recv(self, size):
            self.closed.wait(2)
            return b""

        def close(self):
            self.calls += 1
            self.closed.set()

    transport = Transport()
    shell = brain_server.brain_terminal.Session("one", transport, transport)
    shell.close()
    shell.close()
    assert transport.calls == 1
