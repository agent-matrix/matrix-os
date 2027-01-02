"""The operator decides who has access and what they may do, and nobody else can."""
import json
import sqlite3

import pytest

from tests.test_devices import KEY, SPEC, Gateway

ENG, NEW = "e" * 40, {"name": "anna", "role": "engineer", "permissions": {"knowledge": True, "servers": False}}
ALL = {"knowledge": True, "servers": True}


@pytest.fixture
def start(tmp_path, monkeypatch):
    monkeypatch.delenv("MATRIX_ADMIN_PASSWORD_HASH", raising=False)
    monkeypatch.setenv("MATRIX_BRAIN_IDENTITIES", json.dumps(SPEC))
    made = []

    def start(**kwargs):
        made.append(Gateway(tmp_path / "test.sqlite3", **kwargs))
        return made[-1]
    yield start
    for gateway in made:
        gateway.close()


def me(gateway, key):
    return gateway.call("/api/session", X_Matrix_Token=key)


def act(gateway, path, body, key=KEY):
    return gateway.call("/api/people" + path, body, X_Matrix_Token=key)[:2]


def tools(gateway, key):
    status, data, _ = gateway.call("/mcp", {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, X_Matrix_Token=key)
    return {t["name"] for t in data["result"]["tools"]} if status == 200 else status


def test_add_use_renew_and_remove(start):
    gateway = start()
    status, made = act(gateway, "", NEW)
    assert status == 200 and made["name"] == "anna" and len(made["key"]) >= 40
    assert me(gateway, made["key"])[1]["role"] == "engineer"
    assert "anna" in me(gateway, KEY)[1]["people"]["engineer"]   # can be given a task
    listed = act(gateway, "", None)[1]
    assert made["key"] not in json.dumps(listed)
    fresh = act(gateway, "/anna/key", {})[1]["key"]
    assert me(gateway, made["key"])[0] == 401 and me(gateway, fresh)[0] == 200
    assert me(start(), fresh)[0] == 200   # kept after a restart
    assert act(gateway, "/anna/remove", {})[0] == 200
    assert me(gateway, fresh)[0] == 401
    assert act(gateway, "", NEW)[0] == 409   # the name stays tied to its history
    assert [x["change"] for x in act(gateway, "", None)[1]["log"]] == [
        "removed", "new key, the old one stopped working", "added as engineer"]


def test_only_a_digest_is_stored(start, tmp_path):
    key = act(start(), "", NEW)[1]["key"]
    dump = "\n".join(sqlite3.connect(tmp_path / "test.sqlite3").iterdump())
    assert "anna" in dump and key not in dump


def test_turning_access_off_ends_everything(start):
    gateway = start()
    cookie = gateway.remember(key=ENG)
    session = gateway.open(cookie)
    assert act(gateway, "/eng/update", {"active": False, "permissions": ALL})[0] == 200
    assert me(gateway, ENG)[0] == 401 and tools(gateway, ENG) == 401
    assert gateway.call("/api/session", X_Matrix_Session=session)[0] == 401
    assert gateway.open(cookie) is None
    assert "eng" not in me(gateway, KEY)[1]["people"]["engineer"]
    assert me(start(), ENG)[0] == 401
    assert act(gateway, "/eng/update", {"active": True, "permissions": ALL})[0] == 200
    assert me(gateway, ENG)[0] == 200
    assert gateway.open(cookie) is None   # old browsers do not come back


def test_permissions_limit_the_tools(start):
    gateway = start()
    before = tools(gateway, ENG)
    assert "search_knowledge" in before
    act(gateway, "/eng/update", {"active": True, "permissions": {"knowledge": False, "servers": False}})
    assert before - tools(gateway, ENG) >= {"search_knowledge"}
    assert not any(t.startswith("terminal_") for t in tools(gateway, ENG))
    assert gateway.call("/api/knowledge/search", {"question": "x"}, X_Matrix_Token=ENG)[0] == 403
    assert me(gateway, ENG)[1]["knowledge"] is False


@pytest.mark.parametrize("change", [
    {"role": "operator"}, {"role": "operator", "permissions": {}}, {"name": "owner"}, {"name": "eng"}, {"name": "Anna"},
    {"name": "../x"}, {"name": 5}, {"permissions": {}}, {"permissions": {"knowledge": 1, "servers": 0}},
    {"role": "verifier"}, {"extra": 1}])
def test_bad_requests_add_nobody(start, change):
    gateway = start()
    assert act(gateway, "", {**NEW, **change})[0] in (400, 409)
    assert len(act(gateway, "", None)[1]["people"]) == 1


def test_nobody_else_manages_and_the_operator_cannot_be_locked_out(start):
    gateway = start()
    added = act(gateway, "", {**NEW, "permissions": ALL})[1]["key"]
    for key in (ENG, added):
        assert act(gateway, "", None, key)[0] == 403
        assert act(gateway, "", {**NEW, "name": "bob"}, key)[0] == 403
        assert act(gateway, "/eng/update", {"active": True, "permissions": ALL}, key)[0] == 403
    for path, body in (("/owner/update", {"active": False, "permissions": {}}), ("/owner/key", {}), ("/owner/remove", {})):
        assert act(gateway, path, body)[0] == 404
    for path in ("/eng/key", "/eng/remove"):   # those keys live in the settings
        assert act(gateway, path, {})[0] == 409
    assert me(gateway, KEY)[0] == 200


def test_a_remembered_login_must_confirm(start):
    gateway = start()
    one, two = gateway.open(gateway.remember()), gateway.open(gateway.remember())
    as_ = lambda s, path, body: gateway.call(path, body, X_Matrix_Session=s)[0]
    for path, body in (("/api/people", NEW), ("/api/people/eng/update", {"active": False, "permissions": ALL}),
                       ("/api/connectors/access", {}), ("/api/password-setup", {"email": "a@example.com", "password": "a long fixture password"})):
        assert as_(one, path, body) == 428
    assert me(gateway, ENG)[0] == 200
    for wrong in ("x" * 40, ENG, "", None):   # another person's key is not a confirmation
        assert as_(one, "/api/confirm", {"secret": wrong}) == 403
    assert as_(one, "/api/people", NEW) == 428
    assert as_(one, "/api/confirm", {"secret": KEY}) == 200
    assert as_(one, "/api/people", NEW) == 200
    assert as_(two, "/api/connectors/access", {}) == 428   # only for that login


def test_when_the_rules_cannot_be_read_only_the_operator_gets_in(start):
    gateway = start()
    act(gateway, "/eng/update", {"active": False, "permissions": ALL})
    second = start()

    def broken():
        raise sqlite3.OperationalError("down")
    second.people.connection = broken
    assert me(second, ENG)[0] == 503
    assert second.call("/mcp", {"jsonrpc": "2.0", "id": 1, "method": "ping"}, X_Matrix_Token=KEY)[0] == 200


def test_last_used_is_kept(start):
    gateway = start()
    assert act(gateway, "", None)[1]["people"][0]["last_used"] is None
    tools(gateway, ENG)
    assert act(start(), "", None)[1]["people"][0]["last_used"]
