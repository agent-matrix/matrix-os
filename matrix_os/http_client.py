"""Tiny JSON-over-HTTP client (stdlib only).

Used by the live service adapters. Kept dependency-free (``urllib``) so the
kernel installs with nothing heavier than ``jsonschema`` + ``PyYAML``. Provides
timeouts and bounded exponential-backoff retries (of a POST only when it
cannot have reached the service), and normalises every transport
failure into :class:`ServiceError`.
"""

from __future__ import annotations

import http.client
import json
import socket
import time
import urllib.error
import urllib.request
from typing import Dict, Optional


class ServiceError(RuntimeError):
    """A service call failed (transport error, timeout, or bad HTTP status)."""


def _request(
    method: str,
    url: str,
    payload: Optional[Dict],
    headers: Optional[Dict[str, str]],
    timeout: float,
) -> Dict:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={"Content-Type": "application/json", **(headers or {})},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (trusted URLs)
        body = resp.read().decode("utf-8")
    return json.loads(body) if body.strip() else {}


def _never_sent(exc: Exception) -> bool:
    """True when the service cannot have received the request, so that
    repeating it cannot create the same run, workflow or grant twice."""
    reason = getattr(exc, "reason", exc)
    return isinstance(reason, (ConnectionRefusedError, socket.gaierror))


def get_json(url: str, *, timeout: float = 10.0, headers: Optional[Dict] = None) -> Dict:
    try:
        return _request("GET", url, None, headers, timeout)
    except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as exc:
        raise ServiceError(f"GET {url} failed: {exc}") from exc


def post_json(
    url: str,
    payload: Dict,
    *,
    timeout: float = 30.0,
    headers: Optional[Dict] = None,
    retries: int = 2,
    backoff: float = 0.5,
) -> Dict:
    last: Optional[Exception] = None
    for attempt in range(retries + 1):
        try:
            return _request("POST", url, payload, headers, timeout)
        except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as exc:
            last = exc
            if attempt == retries or not _never_sent(exc):
                break
            time.sleep(backoff * (2 ** attempt))
    raise ServiceError(f"POST {url} failed after {attempt + 1} attempt(s): {last}")
