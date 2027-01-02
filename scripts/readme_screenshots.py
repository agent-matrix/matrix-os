#!/usr/bin/env python3
"""The pictures in README.md, made from sample data: python scripts/readme_screenshots.py [port]

Starts a throwaway dashboard, lets scripts/ui-checks/readme.cjs take the pictures
(needs Playwright: npm i -g playwright) and saves them in docs/screenshots.
No service is called: the systems, AI figures, people and tasks are all invented.
"""
import datetime
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from matrix_os import brain_chat, brain_knowledge, brain_monitor, brain_systems  # noqa: E402
from matrix_os.brain_server import Identities, Ledger, make_server  # noqa: E402

PEOPLE = {"operator": "operator", "claude-code": "engineer", "gitpilot": "engineer", "maintainer": "engineer",
          "dot": "verifier", "matrixlab": "verifier", "langreplay": "verifier"}
os.environ.update({"MATRIX_BRAIN_IDENTITIES": json.dumps({n: {"role": r, "token": (n + "-sample-").ljust(40, "x")} for n, r in PEOPLE.items()}),
                   "SPACE_ID": "example/matrix-os", "SPACE_HOST": "example.hf.space", "HF_READ_TOKEN": "hf_sample"})
NOW = datetime.datetime.now(datetime.timezone.utc)


def ago(minutes):
    return (NOW - datetime.timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ")


SPEED = {"website": 75, "hub": 150, "search": 420, "matrix-ai": 210, "ollabridge": 95, "matrixlab": 130}
brain_systems.services = lambda: {"checked_at": ago(0), "items": [
    {"id": i, "name": n, "about": a, "state": "ok", "detail": "Working", "ms": SPEED[i], "url": page}
    for i, n, a, _url, page, _kind in brain_systems.SERVICES]}
brain_systems.workflows = lambda: {"checked_at": ago(0), "items": [
    {"id": i, "name": n, "about": a, "state": "ok", "detail": "Last run succeeded", "at": ago(300), "run_url": None,
     "url": f"{brain_systems.GITHUB}/{repo}/actions/workflows/{file}"} for i, n, a, repo, file in brain_systems.WORKFLOWS]}
brain_chat.bridge_state = lambda: {"configured": True, "ok": True, "detail": "Working, 11 models offered", "model": "auto"}
brain_monitor.snapshot = lambda *a, **k: {
    "configured": True, "traces": 1284, "generations": 1500, "errors": 18, "error_rate": 0.012,
    "latency_ms": {"p50": 840, "p95": 3100, "basis": "model calls"}, "tokens": 412000, "cost_usd": 1.27, "truncated": False,
    "langfuse_url": "https://us.cloud.langfuse.com", "generated_at": ago(0), "recent": [], "models": []}
brain_knowledge.configured = lambda: False

TASKS = (   # id, goal, target, engineer, verifier, work done, result
    ("docs-016", "Explain the first connection", "agent-matrix/matrix-os", "claude-code", "dot", "", ""),
    ("repair-009", "Review the repair evidence", "ruslanmv/SelfRepair", "gitpilot", "langreplay",
     "The repair touches one file. 15 tests pass.", ""),
    ("mcp-001", "Verify the first MCP call", "agent-matrix/matrix-os", "claude-code", "matrixlab",
     "One approved call runs in the sandbox and keeps its evidence.", ""),
    ("sync-042", "Check the latest catalog import", "agent-matrix/catalog", "maintainer", "matrixlab",
     "The import keeps community entries. 84 tests pass.", ""),
    ("voice-017", "Fix the voice search timeout", "agent-matrix/matrix-hub", "gitpilot", "langreplay",
     "The search now stops after 3 seconds and shows a retry button.", "FAIL"),
    ("race-031", "Fix the race between two dashboard refreshes", "agent-matrix/matrix-hub", "claude-code", "dot",
     "Only the newest refresh may change the page. 15 tests pass.", "PASS"),
)
CHECKS = {"PASS": "Four race scenarios run at this commit. All of them end with the newest data.",
          "FAIL": "The retry works, but a slow answer still replaces the newer one. Steps to repeat it are in the report."}


def fill(path, ids):
    ledger, commit = Ledger(path, ids), "2dbeb8a1" * 5
    for name, goal, target, engineer, verifier, work, result in TASKS:
        ledger.create(("operator", "operator"), {"id": name, "event_id": "c-" + name, "goal": goal, "target": target,
                                                 "engineer": engineer, "verifier": verifier})
        if work:
            ledger.update((engineer, "engineer"), name, "implementation",
                          {"event_id": "i-" + name, "commit": commit, "summary": work})
        if result:
            ledger.update((verifier, "verifier"), name, "verification",
                          {"event_id": "v-" + name, "implementation_event": "i-" + name, "commit": commit, "outcome": result,
                           "summary": CHECKS[result]})
    # spread the sample history over the last hours
    db = sqlite3.connect(path)
    rows = [r[0] for r in db.execute("SELECT rowid FROM events ORDER BY rowid DESC")]
    for place, row in enumerate(rows):
        db.execute("UPDATE events SET created_at=? WHERE rowid=?", (ago(2 + place * 6 + place * place), row))
    db.commit()
    db.close()
    return ledger


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 7869
    ids = Identities(os.environ["MATRIX_BRAIN_IDENTITIES"])
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "sample.sqlite3"
        server = make_server(ids, fill(path, ids), port=port)
        db = sqlite3.connect(path)
        for name, minutes in (("claude-code", 3), ("gitpilot", 26), ("maintainer", 90), ("dot", 12), ("matrixlab", 47), ("langreplay", 8)):
            db.execute("INSERT INTO last_seen(name,at) VALUES(?,?)", (name, ago(minutes)))
        db.commit()
        db.close()
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            return subprocess.run(["node", str(ROOT / "scripts/ui-checks/readme.cjs"), str(port),
                                   str(ROOT / "docs/screenshots")], timeout=100).returncode
        finally:
            server.shutdown()


if __name__ == "__main__":
    sys.exit(main())
