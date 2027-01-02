"""Optional dashboard password for one existing operator.

Run `python -m matrix_os.brain_auth` on a trusted terminal to generate the
MATRIX_ADMIN_PASSWORD_HASH secret. The password never goes in the environment.
"""
from __future__ import annotations

import getpass
import hashlib
import hmac
import os
import re
import sys
import threading
import time
import unicodedata
import warnings
from collections import deque

try:
    from nacl.exceptions import CryptoError
    from nacl.pwhash import argon2id
except (ImportError, OSError):  # Key-only installations need no password backend.
    argon2id = None

# Accept only the helper's exact profile, including canonical unpadded base64
# for the 16-byte salt and 32-byte digest. Bound work before invoking libsodium.
_HASH = re.compile(
    r"\$argon2id\$v=19\$m=65536,t=2,p=1\$[A-Za-z0-9+/]{21}[AQgw]"
    r"\$[A-Za-z0-9+/]{42}[AEIMQUYcgkosw048]"
)
_LIMIT = 5
_WINDOW = 60


def _email_digest(value):
    if not isinstance(value, str) or len(value) > 254 or not value.isascii():
        return None
    value = value.strip().lower()
    if not value.isprintable() or not re.fullmatch(r"[^@\s]+@[^@\s.]+(?:\.[^@\s.]+)+", value):
        return None
    return hashlib.sha256(value.encode()).digest()


def _password_bytes(value):
    if not isinstance(value, str) or len(value) > 1024:
        return None
    value = unicodedata.normalize("NFC", value)
    if not 15 <= len(value) <= 256 or not value.strip() or any(c in value for c in "\0\r\n"):
        return None
    try:
        return value.encode("utf-8")
    except UnicodeEncodeError:  # JSON can contain an unpaired surrogate.
        return None


class LoginThrottled(Exception):
    """Wait before trying password login again. Token access is independent."""


class AdminLogin:
    """One bounded limiter per gateway, shared by all addresses and email guesses."""

    def __init__(self, identities):
        self._name = os.getenv("MATRIX_ADMIN_IDENTITY", "operator")
        self._email = _email_digest(os.getenv("MATRIX_ADMIN_EMAIL"))
        encoded = os.getenv("MATRIX_ADMIN_PASSWORD_HASH", "")
        self.enabled = (argon2id is not None and self._email is not None
                        and identities.role(self._name) == "operator"
                        and _HASH.fullmatch(encoded) is not None)
        self._hash = encoded.encode("ascii") if self.enabled else None
        self._lock = threading.Lock()
        self._failures = deque()

    def confirm(self, name, password):
        """The same check and the same limit, for somebody who is signed in already."""
        return bool(self.enabled and name == self._name and self._check(self._email, password))

    def authenticate(self, email, password):
        return self._check(_email_digest(email), password)

    def _check(self, email, password):
        if not self.enabled:
            return None
        # A single expensive hash at a time. Never queue server threads or
        # trust forwarded IP headers to distinguish guesses for this account.
        if not self._lock.acquire(blocking=False):
            raise LoginThrottled
        try:
            now = time.monotonic()
            while self._failures and self._failures[0] <= now - _WINDOW:
                self._failures.popleft()
            if len(self._failures) >= _LIMIT:
                raise LoginThrottled

            email_ok = hmac.compare_digest(email or bytes(32), self._email)
            supplied = _password_bytes(password)
            # Run the same verifier even for an unknown email.
            try:
                password_ok = supplied is not None and argon2id.verify(self._hash, supplied)
            except CryptoError:
                password_ok = False
            if email_ok and password_ok:
                self._failures.clear()
                return self._name, "operator"
            self._failures.append(now)
            return None
        finally:
            self._lock.release()


def setup(identity, email, password):
    """The settings for password sign-in, for an operator to save. Nothing is kept here."""
    if argon2id is None:
        raise ValueError("Password sign-in is not available in this installation.")
    if _email_digest(email) is None:
        raise ValueError("Enter a valid email address.")
    supplied = _password_bytes(password)
    if supplied is None:
        raise ValueError("Use 15 to 256 characters for the password.")
    settings = {"MATRIX_ADMIN_EMAIL": email.strip().lower(),
                "MATRIX_ADMIN_PASSWORD_HASH": argon2id.str(supplied, opslimit=2, memlimit=64 * 1024 * 1024).decode("ascii")}
    if identity != "operator":
        settings["MATRIX_ADMIN_IDENTITY"] = identity
    return settings


def main():
    if len(sys.argv) != 1:
        raise SystemExit("Run without arguments. Enter a password only at the prompt.")
    if argon2id is None:
        raise SystemExit("Install the Matrix OS terminal extra for password login.")
    try:
        with warnings.catch_warnings():
            # getpass normally falls back to echoing input without a terminal.
            warnings.simplefilter("error", getpass.GetPassWarning)
            first = _password_bytes(getpass.getpass("New Matrix OS password (15–256 characters): "))
            if first is None:
                raise SystemExit("Use a unique password of 15–256 characters.")
            if not hmac.compare_digest(first, _password_bytes(getpass.getpass("Confirm password: ")) or b""):
                raise SystemExit("Passwords do not match.")
    except (getpass.GetPassWarning, EOFError, KeyboardInterrupt, OSError):
        raise SystemExit("Password entry cancelled. Use an interactive terminal.") from None
    print(argon2id.str(first, opslimit=2, memlimit=64 * 1024 * 1024).decode("ascii"))


if __name__ == "__main__":
    main()
