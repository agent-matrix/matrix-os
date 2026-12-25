"""Live status of the Matrix systems for the dashboard. Standard library only.

A fixed list of public addresses is read with GET and nothing else: no
credential is sent, no redirect is followed and no address comes from a
request. Results are cached, so an open dashboard costs each system at most
one request a minute (GitHub: one every ten minutes, because it limits
anonymous readers).
"""
from __future__ import annotations

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

SERVICE_SECONDS = 60
WORKFLOW_SECONDS = 600
TIMEOUT = 10
SLOW_MS = 2500
AGENT = "matrix-os-dashboard/1.0"  # Cloudflare refuses urllib's default agent

HUB = "https://api.matrixhub.io"
SITE = "https://www.matrixhub.io"
SPACES = "https://huggingface.co/spaces/ruslanmv"
GITHUB = "https://github.com/agent-matrix"

# id, name, what it is, address to read, page to open, check
SERVICES = (
    ("website", "MatrixHub website", "Public catalog site", SITE + "/", SITE, "page"),
    ("hub", "Hub API", "Serves the catalog; checks its database", HUB + "/health?check_db=true",
     HUB + "/docs", "health"),
    ("search", "Catalog search", "A real search for “watsonx”",
     HUB + "/catalog/search?q=watsonx&type=mcp_server&limit=5&mode=keyword&include_pending=true&with_rag=false",
     SITE + "/?q=watsonx&type=mcp_server", "search"),
    ("matrix-ai", "Matrix AI", "Chat and planning service", "https://ruslanmv-matrix-ai.hf.space/healthz",
     SPACES + "/matrix-ai", "health"),
    ("ollabridge", "OllaBridge", "Gateway to the AI models", "https://api.ollabridge.com/health",
     "https://ollabridge.com", "health"),
    ("matrixlab", "MatrixLab", "Sandboxes for testing servers", "https://ruslanmv-matrixlab.hf.space/",
     SPACES + "/matrixlab", "page"),
)

# id, name, what it does, repository, workflow file
WORKFLOWS = (
    ("deploy", "Deploy the Hub", "Puts the newest version on the server", "matrix-hub", "deploy.yml"),
    ("registry", "Sync the MCP Registry", "Weekly catalog update", "catalog", "sync.yml"),
    ("ibm", "Sync IBM servers", "IBM Context Forge entries", "catalog", "addons.yml"),
    ("import", "Import into the database", "Copies the catalog to the Hub", "matrixhub-db",
     "sync-db-from-catalog.yml"),
)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_opener = build_opener(_NoRedirect)


def _get(url, limit=400_000):
    """(status, body, milliseconds); status 0 when there was no answer."""
    started = time.monotonic()
    try:
        with _opener.open(Request(url, headers={"User-Agent": AGENT}), timeout=TIMEOUT) as resp:
            status, body = resp.status, resp.read(limit)
    except HTTPError as exc:
        with exc:
            status, body = exc.code, b""
    except (URLError, TimeoutError, OSError):
        status, body = 0, b""
    return status, body, round((time.monotonic() - started) * 1000)


def judge(kind, status, body, ms):
    """(state, detail): state is ok, slow, down or unknown."""
    if status == 0:
        return "down", "No answer"
    if status in (403, 429):
        return "unknown", f"Refused the check (HTTP {status})"
    if status != 200:
        return "down", f"Error (HTTP {status})"
    if kind != "page":
        try:
            data = json.loads(body)
        except ValueError:
            return "down", "Unreadable answer"
        if kind == "search" and not (isinstance(data, dict) and data.get("items")):
            return "down", "Search found nothing"
        if kind == "health" and not (isinstance(data, dict) and (data.get("status") == "ok" or data.get("ok") is True)
                                     and data.get("db", "ok") == "ok"):
            return "down", "Reports a problem"
    if ms > SLOW_MS:
        return "slow", "Works, but slowly"
    return "ok", "Working"


def check_service(entry):
    sid, name, about, url, page, kind = entry
    status, body, ms = _get(url)
    state, detail = judge(kind, status, body, ms)
    return {"id": sid, "name": name, "about": about, "state": state, "detail": detail,
            "ms": ms if status else None, "url": page}


def check_workflow(entry):
    wid, name, about, repo, file = entry
    out = {"id": wid, "name": name, "about": about, "state": "unknown", "detail": "GitHub did not answer",
           "at": None, "url": f"{GITHUB}/{repo}/actions/workflows/{file}", "run_url": None}
    status, body, _ms = _get(
        f"https://api.github.com/repos/agent-matrix/{repo}/actions/workflows/{file}/runs?per_page=10")
    if status in (403, 429):
        out["detail"] = "GitHub's hourly limit is reached"
        return out
    try:
        runs = json.loads(body)["workflow_runs"] if status == 200 else None
        run = next((r for r in runs if r.get("conclusion") != "skipped"), None) if runs is not None else None
    except (ValueError, KeyError, TypeError, AttributeError):
        return out
    if runs is None:
        return out
    if run is None:
        out["detail"] = "Never run"
        return out
    out["at"] = run.get("run_started_at") or run.get("created_at")
    link = str(run.get("html_url") or "")
    out["run_url"] = link if link.startswith(GITHUB + "/") else None
    if run.get("status") != "completed":
        out.update(state="running", detail="Running now")
    elif run.get("conclusion") == "success":
        out.update(state="ok", detail="Last run succeeded")
    elif run.get("conclusion") == "cancelled":
        out.update(state="unknown", detail="Last run was cancelled")
    else:
        out.update(state="down", detail="Last run failed")
    return out


class _Cached:
    def __init__(self, seconds, check, entries):
        self.seconds, self.check, self.entries = seconds, check, entries
        self.lock = threading.Lock()   # one refresh at a time; others wait for its result
        self.at, self.data = None, None

    def get(self):
        with self.lock:
            if self.at is None or time.monotonic() - self.at >= self.seconds:
                with ThreadPoolExecutor(max_workers=len(self.entries)) as pool:
                    rows = list(pool.map(self.check, self.entries))
                self.data = {"checked_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                             "items": rows}
                self.at = time.monotonic()
            return self.data

    def last(self):
        return self.data   # no check: whoever asks must not wait


_services = _Cached(SERVICE_SECONDS, lambda e: check_service(e), SERVICES)
_workflows = _Cached(WORKFLOW_SECONDS, lambda e: check_workflow(e), WORKFLOWS)


def services():
    return _services.get()


def workflows():
    return _workflows.get()


def reset_cache():
    for c in (_services, _workflows):
        with c.lock:
            c.at = c.data = None


def last_known():
    """Name and state of everything, from the latest check, or nothing before the first one."""
    return [row for source in (_services, _workflows) for row in (source.last() or {"items": []})["items"]]
