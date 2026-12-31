"""Synthetic credentials only. No HTTP, real identities or secrets."""
import getpass
import sys
import threading
import warnings
from unittest.mock import Mock

import pytest

from matrix_os import brain_auth as auth

EMAIL = "test@example.invalid"
PASSWORD = "a temporary fixture for café"


@pytest.fixture(scope="module")
def encoded():
    return auth.argon2id.str(PASSWORD.encode()).decode()


@pytest.fixture
def identities(monkeypatch, encoded):
    monkeypatch.setenv("MATRIX_ADMIN_EMAIL", EMAIL)
    monkeypatch.setenv("MATRIX_ADMIN_PASSWORD_HASH", encoded)
    monkeypatch.delenv("MATRIX_ADMIN_IDENTITY", raising=False)
    roles = {"operator": "operator", "owner": "operator", "developer": "engineer"}
    return Mock(role=roles.get)


def test_existing_operator_and_explicit_alias(identities, monkeypatch):
    gate = auth.AdminLogin(identities)
    assert gate.enabled
    assert gate.authenticate(" TEST@example.invalid ", PASSWORD) == ("operator", "operator")
    assert gate.authenticate(EMAIL, PASSWORD + " ") is None
    assert gate.authenticate("other@example.invalid", PASSWORD) is None
    monkeypatch.setenv("MATRIX_ADMIN_IDENTITY", "owner")
    alias = auth.AdminLogin(identities)
    assert alias.authenticate(EMAIL, PASSWORD[:-1] + "e\u0301") == ("owner", "operator")


@pytest.mark.parametrize(("key", "invalid"), [
    ("EMAIL", None), ("EMAIL", "test"), ("EMAIL", "a@b@x.invalid"),
    ("IDENTITY", "developer"), ("IDENTITY", "missing"), ("IDENTITY", ""),
    ("PASSWORD_HASH", None), ("PASSWORD_HASH", PASSWORD), ("PASSWORD_HASH", "x" * 8000),
])
def test_unusable_configuration_disables_login(identities, monkeypatch, key, invalid):
    name = "MATRIX_ADMIN_" + key
    if invalid is None:
        monkeypatch.delenv(name)
    else:
        monkeypatch.setenv(name, invalid)
    gate = auth.AdminLogin(identities)
    assert not gate.enabled
    assert gate.authenticate(EMAIL, PASSWORD) is None


def test_optional_backend_absent(identities, monkeypatch):
    monkeypatch.setattr(auth, "argon2id", None)
    assert not auth.AdminLogin(identities).enabled


def test_no_arbitrary_hash_parameters(identities, encoded, monkeypatch):
    for bad in (encoded.replace("65536", "999999999"), encoded.replace("t=2", "t=1"),
                encoded.replace("argon2id", "argon2i"), encoded[:-1], encoded + "\n"):
        monkeypatch.setenv("MATRIX_ADMIN_PASSWORD_HASH", bad)
        assert not auth.AdminLogin(identities).enabled


def test_limit_is_shared_and_expires(identities, monkeypatch):
    gate = auth.AdminLogin(identities)
    clock = Mock(return_value=100)
    verify = Mock(return_value=True)
    monkeypatch.setattr(auth, "time", Mock(monotonic=clock))
    monkeypatch.setattr(auth.argon2id, "verify", verify)
    for n in range(5):
        assert gate.authenticate(f"wrong-{n}@example.invalid", PASSWORD) is None
    assert verify.call_count == 5  # Unknown emails still incur password verification.
    clock.return_value = 159.9
    with pytest.raises(auth.LoginThrottled):
        gate.authenticate(EMAIL, PASSWORD)
    assert verify.call_count == 5
    clock.return_value = 160
    assert gate.authenticate(EMAIL, PASSWORD) == ("operator", "operator")


def test_only_one_memory_intensive_check_at_once(identities, monkeypatch):
    gate = auth.AdminLogin(identities)
    entered, finish = threading.Event(), threading.Event()

    def wait_for_test(*args):
        entered.set()
        return finish.wait(5)

    monkeypatch.setattr(auth.argon2id, "verify", wait_for_test)
    worker = threading.Thread(target=gate.authenticate, args=(EMAIL, PASSWORD))
    worker.start()
    try:
        assert entered.wait(2)
        with pytest.raises(auth.LoginThrottled):
            gate.authenticate(EMAIL, PASSWORD)
    finally:
        finish.set()
        worker.join()
    assert gate.authenticate(EMAIL, PASSWORD) == ("operator", "operator")


@pytest.mark.parametrize("value", [None, {}, " " * 16, "x" * 14, "x" * 257, PASSWORD + "\ud800"])
def test_malformed_password_is_rejected(identities, value):
    assert auth.AdminLogin(identities).authenticate(EMAIL, value) is None


def test_helper_random_salt_and_round_trip(identities, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["brain_auth"])
    monkeypatch.setattr(getpass, "getpass", lambda prompt: PASSWORD)
    outputs = []
    for _ in range(2):
        auth.main()
        capture = capsys.readouterr()
        assert not capture.err and PASSWORD not in capture.out
        result = capture.out.strip()
        monkeypatch.setenv("MATRIX_ADMIN_PASSWORD_HASH", result)
        assert auth.AdminLogin(identities).authenticate(EMAIL, PASSWORD) == ("operator", "operator")
        outputs.append(result)
    assert outputs[0] != outputs[1]


def test_helper_refuses_arguments_mismatch_and_echo(monkeypatch, capsys):
    def echoing(prompt):
        warnings.warn("No tty", getpass.GetPassWarning)
        return PASSWORD

    monkeypatch.setattr(sys, "argv", ["brain_auth", "unexpected"])
    with pytest.raises(SystemExit, match="without arguments"):
        auth.main()
    monkeypatch.setattr(sys, "argv", ["brain_auth"])
    monkeypatch.setattr(getpass, "getpass", Mock(side_effect=[PASSWORD, PASSWORD + "x"]))
    with pytest.raises(SystemExit, match="do not match"):
        auth.main()
    monkeypatch.setattr(getpass, "getpass", echoing)
    with pytest.raises(SystemExit, match="interactive terminal"):
        auth.main()
    assert capsys.readouterr() == ("", "")
