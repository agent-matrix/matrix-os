"""Langfuse summary for the Brain's Monitor page. Standard library only.

Reads the last 24 hours of observations from the Langfuse public API
(GET /api/public/v2/observations) with LANGFUSE_PUBLIC_KEY / SECRET_KEY /
BASE_URL and reduces them to what a developer wants at a glance: request
and model-call counts, error rate, latency percentiles, tokens, cost, top
models and the latest traces. Results are cached for 30 seconds.

Only Langfuse's operational fields are read (names, types, levels, models,
times, usage, cost); inputs, outputs and metadata are never requested.

record() also sends one trace for each answer of the dashboard's chat, over
OpenTelemetry's JSON format: who answered, model, time and success. Question and
answer are included only when LANGFUSE_STORE_TEXT is true, without keys,
passwords, email addresses and long numbers.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

CACHE_SECONDS = 30
WINDOW_HOURS = 24
FIELDS = "core,basic,usage,model"
PAGE_SIZE = 500
MAX_PAGES = 4          # at most 2,000 observations per refresh

_cache: dict = {"at": 0.0, "data": None}
_lock = threading.Lock()


def configured() -> bool:
    return bool(os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY"))


class _NoRedirect(HTTPRedirectHandler):
    """Never follow redirects: a 30x must not carry the Basic credential elsewhere."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_opener = build_opener(_NoRedirect)


def base_url() -> str:
    """The configured Langfuse origin, or "" if it is not a plain https origin."""
    raw = (os.getenv("LANGFUSE_BASE_URL") or os.getenv("LANGFUSE_HOST")
           or "https://cloud.langfuse.com").rstrip("/")
    try:
        u = urlsplit(raw)
    except ValueError:
        return ""
    loopback = u.hostname in ("127.0.0.1", "localhost")  # tests and local Langfuse only
    if u.scheme != "https" and not (u.scheme == "http" and loopback):
        return ""
    if not u.hostname or u.username or u.password or u.query or u.fragment or u.path not in ("", "/"):
        return ""
    return f"{u.scheme}://{u.netloc}"


def _parse_time(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def _percentile(values, q):
    if not values:
        return None
    values = sorted(values)
    k = max(0, min(len(values) - 1, int(round(q * (len(values) - 1)))))
    return round(values[k])


def fetch_observations(now=None):
    """Observations of the last WINDOW_HOURS, following Langfuse's cursor.

    Returns (rows, truncated): truncated is True when MAX_PAGES was reached
    with more pages left.
    """
    base = base_url()
    if not base:
        raise ValueError("LANGFUSE_BASE_URL must be a plain https origin")
    now = now or datetime.now(timezone.utc)
    query = {
        "fields": FIELDS,
        "fromStartTime": (now - timedelta(hours=WINDOW_HOURS)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "toStartTime": (now + timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "limit": str(PAGE_SIZE),
    }
    auth = base64.b64encode(
        f"{os.environ['LANGFUSE_PUBLIC_KEY']}:{os.environ['LANGFUSE_SECRET_KEY']}".encode()).decode()
    rows, cursor = [], None
    for _ in range(MAX_PAGES):
        params = dict(query, **({"cursor": cursor} if cursor else {}))
        req = Request(f"{base}/api/public/v2/observations?{urlencode(params)}",
                      headers={"Authorization": "Basic " + auth, "Accept": "application/json"})
        with _opener.open(req, timeout=10) as resp:
            if resp.status != 200:          # a refused redirect surfaces here
                raise HTTPError(req.full_url, resp.status, "unexpected status", resp.headers, None)
            payload = json.loads(resp.read().decode())
        page = payload.get("data") or []
        if not isinstance(page, list):
            raise ValueError("unexpected Langfuse response")
        rows.extend(r for r in page if isinstance(r, dict))
        cursor = (payload.get("meta") or {}).get("cursor")
        if not cursor or not page:
            return rows, False
    return rows, True


def _auth():
    return "Basic " + base64.b64encode(
        f"{os.environ['LANGFUSE_PUBLIC_KEY']}:{os.environ['LANGFUSE_SECRET_KEY']}".encode()).decode()


def project():
    """Name and address of the Langfuse project that the keys belong to, or None."""
    base = base_url()
    if not (configured() and base):
        return None
    try:
        with _opener.open(Request(base + "/api/public/projects", headers={"Authorization": _auth()}), timeout=8) as resp:
            found = json.loads(resp.read(100_000))["data"][0]
        return {"name": str(found["name"])[:80], "url": f"{base}/project/{quote(str(found['id']), safe='')}/traces"}
    except (HTTPError, URLError, HTTPException, OSError, ValueError, KeyError, IndexError, TypeError):
        return None


NOT_STORED = "Text is not stored"   # shown in Langfuse in place of question and answer

# Never stored, wherever the text goes: keys, passwords and ways to reach a person.
_SECRETS = [(re.compile(p, re.I | re.S), r) for p, r in (
    (r"-----BEGIN [^-]*PRIVATE KEY-----.*?(-----END [^-]*-----|$)", "[key]"),
    (r"\b(gh[pousr]_|github_pat_|hf_|sk-|pk-|xox[abprs]-|glpat-|AKIA|AIza|eyJ)[\w.+/=-]{8,}", "[key]"),
    (r"(://[^\s:/@]+:)[^\s@/]+@", r"\1[password]@"),
    (r"(\bbearer\s+)[\w.+/=-]{8,}", r"\1[key]"),
    (r"((?:password|passwd|passphrase|pwd|contraseña)[\"']?\s*(?:is|es|è|[:=])\s*[\"']?)[^\s\"',;]+", r"\1[password]"),
    (r"((?:secret|token|key)[\"']?\s*[:=]\s*[\"']?)[^\s\"',;]{6,}", r"\1[key]"),
    (r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", "[email]"),
    (r"(?<![\w.])(?!(?:19|20)\d\d-\d\d-\d\d)\+?\d(?:[ ().-]?\d){8,18}(?![\w.])", "[number]"),
    (r"\b(?=[\w+/=-]*\d)(?=[\w+/=-]*[a-z])[\w+/=-]{32,}", "[key]"),
)]


def shown(text):
    """What Langfuse gets for a question or an answer."""
    if not stores_text():
        return NOT_STORED
    text = text[:20_000]
    for pattern, replacement in _SECRETS:
        text = pattern.sub(replacement, text)
    return text[:4000]


def stores_text():
    return configured() and os.getenv("LANGFUSE_STORE_TEXT", "").strip().lower() in ("1", "true", "yes")


def _send(name, started, ended, model, failed, chat="", question="", answer=""):
    values = {"langfuse.trace.name": name, "langfuse.observation.input": shown(question),
              "langfuse.observation.output": "Failed" if failed else shown(answer),
              "langfuse.observation.type": "generation" if model else "span",
              "langfuse.observation.level": "ERROR" if failed else "DEFAULT"}
    if chat:
        values["langfuse.session.id"] = chat   # one session for each chat
    if model:
        values["langfuse.observation.model.name"] = model
    span = {"traceId": secrets.token_hex(16), "spanId": secrets.token_hex(8), "name": name, "kind": 3,
            "startTimeUnixNano": str(started), "endTimeUnixNano": str(ended),
            "attributes": [{"key": k, "value": {"stringValue": v}} for k, v in values.items()],
            "status": {"code": 2 if failed else 1}}
    service = [{"key": "service.name", "value": {"stringValue": "matrix-os"}}]
    body = {"resourceSpans": [{"resource": {"attributes": service},
                               "scopeSpans": [{"scope": {"name": "matrix-os"}, "spans": [span]}]}]}
    try:
        with _opener.open(Request(base_url() + "/api/public/otel/v1/traces", data=json.dumps(body).encode(),
                                  headers={"Authorization": _auth(), "Content-Type": "application/json",
                                           "x-langfuse-ingestion-version": "4"}), timeout=10) as resp:
            resp.read(1000)
    except (HTTPError, URLError, HTTPException, OSError, ValueError):
        pass   # monitoring never gets in the way of an answer


def record(name, started, model="", failed=False, chat="", question="", answer=""):
    """Send one chat answer to Langfuse in the background, when it is set up."""
    if configured() and base_url():
        threading.Thread(target=_send, args=(name, started, time.time_ns(), model, failed, chat, question, answer), daemon=True).start()


def run_body(record, started, ended):
    """One pilot run as a trace of spans. Identifiers, states and timings only: never text."""
    trace = str(record.get("trace_id") or record.get("run_id") or "")
    trace_id = hashlib.sha256(trace.encode()).hexdigest()[:32]
    root_id = hashlib.sha256(b"root:" + trace.encode()).hexdigest()[:16]
    verdict = str(record.get("verdict") or "pending")
    failed = verdict not in ("pass", "pending")

    def attributes(values):
        return [{"key": k, "value": {"stringValue": str(v)}} for k, v in values.items()]

    meta = {f"langfuse.observation.metadata.{k}": record.get(k, "") for k in
            ("run_id", "plan_id", "workflow_id", "job_id", "stage", "profile", "needs_reconciliation")}
    root = {"traceId": trace_id, "spanId": root_id, "name": "matrix-os pilot run", "kind": 1,
            "startTimeUnixNano": str(started), "endTimeUnixNano": str(ended),
            "attributes": attributes({"langfuse.trace.name": "matrix-os pilot run",
                                      "langfuse.session.id": record.get("run_id", ""),
                                      "langfuse.observation.type": "span",
                                      "langfuse.observation.output": verdict,
                                      "langfuse.observation.level": "ERROR" if failed else "DEFAULT", **meta}),
            "status": {"code": 2 if failed else 1}}
    spans = [root]
    for index, step in enumerate(record.get("steps") or []):
        ok = step.get("ok") is not False
        detail = {f"langfuse.observation.metadata.{k}": v for k, v in step.items()
                  if k in ("status", "verdict", "job", "accepted", "error")}
        spans.append({"traceId": trace_id, "parentSpanId": root_id, "name": str(step.get("name", "step")),
                      "spanId": hashlib.sha256(f"{trace}:{index}".encode()).hexdigest()[:16], "kind": 1,
                      "startTimeUnixNano": str(step.get("started", started)),
                      "endTimeUnixNano": str(step.get("ended", ended)),
                      "attributes": attributes({"langfuse.observation.type": "span",
                                                "langfuse.observation.level": "DEFAULT" if ok else "ERROR",
                                                **detail}),
                      "status": {"code": 1 if ok else 2}})
    service = [{"key": "service.name", "value": {"stringValue": "matrix-os"}}]
    return {"resourceSpans": [{"resource": {"attributes": service},
                               "scopeSpans": [{"scope": {"name": "matrix-os"}, "spans": spans}]}]}


def _send_run(body):
    try:
        with _opener.open(Request(base_url() + "/api/public/otel/v1/traces", data=json.dumps(body).encode(),
                                  headers={"Authorization": _auth(), "Content-Type": "application/json",
                                           "x-langfuse-ingestion-version": "4"}), timeout=10) as resp:
            resp.read(1000)
    except (HTTPError, URLError, HTTPException, OSError, ValueError):
        pass   # monitoring never gets in the way of a run


def record_run(record, started, ended):
    """Send one pilot run to Langfuse in the background, when it is set up."""
    if configured() and base_url():
        thread = threading.Thread(target=_send_run, args=(run_body(record, started, ended),), daemon=True)
        thread.start()
        return thread
    return None


def summarize(rows, truncated=False):
    traces = {}
    gen_latency, all_latency = [], []
    models: dict = {}
    tokens = cost = 0.0
    errors = generations = 0
    project = None
    for r in rows:
        project = project or r.get("projectId")
        start, end = _parse_time(r.get("startTime")), _parse_time(r.get("endTime"))
        ms = (end - start).total_seconds() * 1000 if start and end else None
        level = str(r.get("level") or "DEFAULT")
        kind = str(r.get("type") or "SPAN")
        if level == "ERROR":
            errors += 1
        if kind == "GENERATION":
            generations += 1
            if ms is not None:
                gen_latency.append(ms)
            model = r.get("model") or r.get("providedModelName")
            if model:
                models[model] = models.get(model, 0) + 1
        if ms is not None:
            all_latency.append(ms)
        tokens += float(r.get("totalUsage") or 0)
        cost += float(r.get("totalCost") or 0)
        tid = r.get("traceId")
        t = traces.setdefault(tid, {"trace_id": tid, "name": None, "start": None, "ms": None,
                                    "observations": 0, "errors": 0, "models": set()})
        t["observations"] += 1
        t["errors"] += level == "ERROR"
        if kind == "GENERATION" and (r.get("model") or r.get("providedModelName")):
            t["models"].add(r.get("model") or r.get("providedModelName"))
        if r.get("parentObservationId") in (None, "") or r.get("isRootObservation"):
            t["name"], t["start"], t["ms"] = r.get("name"), r.get("startTime"), ms
        elif t["start"] is None or (r.get("startTime") or "") < t["start"]:
            t["start"] = t["start"] or r.get("startTime")
            t["name"] = t["name"] or r.get("name")
    base = base_url()
    recent = sorted(traces.values(), key=lambda t: t["start"] or "", reverse=True)[:25]
    for t in recent:
        t["models"] = sorted(t["models"])
        t["ms"] = round(t["ms"]) if t["ms"] is not None else None
        t["url"] = (f"{base}/project/{quote(str(project), safe='')}/traces/{quote(str(t['trace_id']), safe='')}"
                    if base and project and t["trace_id"] else None)
    return {
        "configured": True,
        "window_hours": WINDOW_HOURS,
        "traces": len(traces),
        "observations": len(rows),
        "generations": generations,
        "errors": errors,
        "error_rate": round(errors / len(rows), 4) if rows else 0.0,
        "latency_ms": {"p50": _percentile(gen_latency or all_latency, 0.5),
                       "p95": _percentile(gen_latency or all_latency, 0.95),
                       "basis": "model calls" if gen_latency else "all observations"},
        "tokens": int(tokens),
        "cost_usd": round(cost, 6),
        "models": sorted(({"model": m, "calls": n} for m, n in models.items()),
                         key=lambda x: -x["calls"])[:8],
        "recent": recent,
        "langfuse_url": f"{base}/project/{quote(str(project), safe='')}" if project else base,
        "truncated": bool(truncated),
    }


_fetch_lock = threading.Lock()   # one Langfuse fetch at a time; others reuse its result


def snapshot():
    """Cached summary, or a small status dict when unavailable."""
    if not configured():
        return {"configured": False}
    with _lock:
        if _cache["data"] is not None and time.time() - _cache["at"] < CACHE_SECONDS:
            return _cache["data"]
    with _fetch_lock:
        with _lock:   # another request may have refreshed it while we waited
            if _cache["data"] is not None and time.time() - _cache["at"] < CACHE_SECONDS:
                return _cache["data"]
        try:
            data = summarize(*fetch_observations())
        except HTTPError as exc:
            return {"configured": True, "error": f"langfuse HTTP {exc.code}"}
        except (URLError, HTTPException, TimeoutError, OSError, ValueError):
            return {"configured": True, "error": "langfuse unreachable or misconfigured"}
        data["generated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        with _lock:
            _cache.update(at=time.time(), data=data)
        return data


def reset_cache():
    with _lock:
        _cache.update(at=0.0, data=None)
