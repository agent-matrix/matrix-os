#!/usr/bin/env python3
"""Rehearse one governed repair on a private copy of hello-mcp. Nothing is pushed or published.

    python scripts/repair_demo.py propose --consent-by NAME     # seed, detect, propose, verify, then stop
    (a person approves or rejects the patch on the Runs page of the dashboard)
    python scripts/repair_demo.py finish                        # apply the approved patch and check again

Who does what:
    hello-mcp     its own harness starts the server without network and reads the greeting
    Maintainer    counts two separate wrong greetings and hands over one incident
    SelfRepair    gates the single attempt on an approved scope and evidence
    GitPilot      checks the proposed patch against the one allowed file
    LangReplay    judges the recordings before and after the patch, with an unchanged guard
    a person      approves or rejects. This script never approves for them

The failure is seeded on purpose. The patch comes from Matrix AI by default. `--coder fixture`
uses a fixed answer instead, for offline tests, and the record says so.

Environment: MATRIX_PILOT_DIR (private), MATRIX_HELLO_ROOT (pristine checkout), PILOT_PYTHON
(mcp==1.12.4, pydantic==2.13.5). Run with an interpreter that has GitPilot, SelfRepair and PyYAML,
and with LangReplay's src and Matrix Maintainer on PYTHONPATH.
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("SELFREPAIR_ENV", "test")
PATH = "agents/hello_world/server_stdio.py"
REPOSITORY = "ruslanmv/hello-mcp"
GOOD = "Hello, stdio World!"
SEEDED = "Hello, broken World!"
AI_URL = "https://ruslanmv-matrix-ai.hf.space/v1/chat"
LABELS = {"case": "hello greeting", "guard": "tool listing"}

# Runs in PILOT_PYTHON. The harness comes from the pristine checkout, never from the candidate.
PROBE = r'''
import asyncio, hashlib, json, runpy, sys
harness, entry, approved = sys.argv[1:4]
space = runpy.run_path(harness)
seen = {}
class Client(space["StdioClient"]):
    async def request(self, method, params):
        result = await super().request(method, params)
        seen[method] = result
        return result
calibrate = space["calibrate"]
calibrate.__globals__.update(ENTRY=__import__("pathlib").Path(entry), SOURCE_SHA256=approved)
report = asyncio.run(calibrate(timeout=12, client_factory=Client))
content = (seen.get("tools/call") or {}).get("content") or [{}]
report["text"] = str(content[0].get("text", ""))[:200]
report["tools"] = json.dumps((seen.get("tools/list") or {}).get("tools"), sort_keys=True)
print(json.dumps(report))
'''


def sha(text) -> str:
    data = text if isinstance(text, bytes) else text.encode()
    return "sha256:" + hashlib.sha256(data).hexdigest()


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def need(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        sys.exit(f"{name} is required")
    return value


def git(repo: Path, *args: str, **kwargs) -> str:
    env = {"PATH": os.environ.get("PATH", os.defpath), "HOME": str(repo), "GIT_CONFIG_NOSYSTEM": "1",
           "GIT_ALLOW_PROTOCOL": "", "GIT_AUTHOR_NAME": "repair rehearsal", "GIT_COMMITTER_NAME": "repair rehearsal",
           "GIT_AUTHOR_EMAIL": "rehearsal@localhost", "GIT_COMMITTER_EMAIL": "rehearsal@localhost"}
    return subprocess.run(["git", *args], cwd=repo, env=env, check=True, capture_output=True, text=True,
                          timeout=60, **kwargs).stdout


def observe(source: str) -> dict:
    """Start one server from this exact source in the hello-mcp harness: no network, one call."""
    with tempfile.TemporaryDirectory(prefix="repair-observe-") as tmp:
        entry = Path(tmp) / "server_stdio.py"
        entry.write_text(source)
        out = subprocess.run(
            [need("PILOT_PYTHON"), "-I", "-B", "-c", PROBE,
             str(Path(need("MATRIX_HELLO_ROOT")).resolve() / "scripts/hello_calibration.py"), str(entry),
             hashlib.sha256(source.encode()).hexdigest()],
            capture_output=True, text=True, timeout=40, env={"PATH": os.defpath, "LANG": "C.UTF-8"})
    if out.returncode:
        raise RuntimeError("the harness did not report: " + out.stderr[-300:])
    report = json.loads(out.stdout)
    report["result"] = {"exact_greeting": "exact_greeting", "unexpected_greeting": "wrong_greeting"}.get(
        report["reason"], "uncertain")
    return report


def ask_model(source: str) -> tuple[str, str]:
    """Ask Matrix AI for a one-line replacement. Its answer is data: only the exact line is used."""
    numbered = "\n".join(f"{n}: {line}" for n, line in enumerate(source.splitlines(), 1))
    prompt = ("A health check failed. Calling the MCP tool `hello` must return exactly the text "
              f"`{GOOD}`, but it returns something else. Fix this Python file by changing one line. "
              'Reply with only JSON, no markdown: {"line": <number>, "replacement": "<the full corrected '
              'line>"}\n\n' + numbered)
    request = urllib.request.Request(
        os.environ.get("REPAIR_AI_URL", AI_URL), data=json.dumps({"messages": [{"role": "user", "content": prompt}]}).encode(),
        headers={"Content-Type": "application/json", "User-Agent": "matrix-os-repair-rehearsal"})
    with urllib.request.urlopen(request, timeout=60) as reply:
        answer = json.loads(reply.read(200_000))["answer"]
    found = re.search(r"\{.*\}", answer, re.S)
    change = json.loads(found.group(0)) if found else {}
    lines = source.splitlines(keepends=True)
    number, text = change.get("line"), change.get("replacement")
    if type(number) is not int or not 1 <= number <= len(lines) or not isinstance(text, str) or "\n" in text:
        raise RuntimeError("the model did not return one usable line")
    # Models often drop leading spaces. Keep the original line's indentation, take only its content.
    original = lines[number - 1]
    lines[number - 1] = original[:len(original) - len(original.lstrip())] + text.strip() + "\n"
    return "".join(lines), "matrix-ai"


def diff(before: str, after: str) -> str:
    body = "".join(difflib.unified_diff(before.splitlines(True), after.splitlines(True), f"a/{PATH}", f"b/{PATH}"))
    return f"diff --git a/{PATH} b/{PATH}\n" + body if body else ""


class Files:
    def __init__(self):
        self.root = Path(need("MATRIX_PILOT_DIR")).resolve() / "repairs"
        self.root.mkdir(parents=True, exist_ok=True)
        os.chmod(self.root, 0o700)

    def save(self, record):
        record["updated_at"] = now()
        target = self.root / f"{record['id']}.json"
        draft = target.with_suffix(".tmp")
        draft.write_text(json.dumps(record, indent=2))
        os.chmod(draft, 0o600)
        draft.replace(target)


def watch_for(directory: Path, consent: bool, approved: dict):
    from matrix_codex.maintenance_watch import Watch
    return Watch(directory / "watch.db", now=lambda: int(time.time()), consent=lambda _e: consent,
                 recheck=lambda _incident, revision: revision == approved.get("revision"))


def enrollment(owner: str, base: str, source: str):
    from matrix_codex.maintenance_watch import Enrollment
    row = {"publisher": "io.github.ruslanmv", "product_id": "hello-mcp", "version": "0.1.0", "transport": "stdio",
           "manifest_digest": sha("rehearsal manifest"), "artifact_digest": sha(source),
           "fixture_id": "hello-greeting@" + sha(GOOD), "support_scope": "read-only-health",
           "expires_at": datetime.fromtimestamp(time.time() // 86400 * 86400 + 2 * 86400, timezone.utc).isoformat()}
    return Enrollment.from_catalog(row, owner=owner, environment="local-rehearsal", revision=base, daily=True)


def recorded(watch, entry, source, steps, **schedule):
    from matrix_codex.maintenance_watch import Observation
    job = watch.schedule(entry, **schedule)
    check = watch.dispatch(entry, job)
    report = observe(source)
    verdict = "pass" if report["result"] == "exact_greeting" else report["result"]
    evidence = sha(json.dumps([check.request_id, report["source_sha256"], report["text"]]))
    outcome = watch.record(entry, job, Observation(check.request_id, check.revision, int(time.time()), verdict,
                                                   report["calls_sent"], "matrixlab-observer", evidence))
    steps.append({"name": "check", "reason": schedule.get("reason", "release"), "greeting": report["text"],
                  "outcome": outcome, "at": now()})
    return outcome


def propose(args) -> int:
    from fastapi.testclient import TestClient
    from gitpilot.repair.scoped import Candidate, Permit, Result, binding, digest as gp_digest, scoped_app
    from gitpilot.repair.scoped import Ports as PilotPorts
    from langreplay import lm_replay
    from langreplay.cases import Case as ReplayCase, save_case
    from langreplay.config import Config
    from langreplay.model import Trace
    from langreplay.replay import replay
    from langreplay.store import Store
    from langreplay.targets import TargetResult
    from selfrepair.agent_repair import pipeline, workspace
    from selfrepair.agent_repair.maintenance import Case, Grant, Ports, RepairGate
    from selfrepair.agent_repair.settings import AgentRepairSettings
    from selfrepair.coders.gitpilot_client import RepairResponse

    files, steps = Files(), []
    work = Path(tempfile.mkdtemp(prefix="work-", dir=files.root))
    repo = work / "hello-mcp"
    (repo / PATH).parent.mkdir(parents=True)
    pristine = (Path(need("MATRIX_HELLO_ROOT")) / PATH).read_text()
    if pristine.count(GOOD) != 1:
        sys.exit("the pristine server does not contain the expected greeting once")
    broken = pristine.replace(GOOD, SEEDED)
    (repo / PATH).write_text(broken)
    git(repo, "init", "-q", "-b", "ultimate")
    git(repo, "add", PATH)
    git(repo, "commit", "-q", "-m", "Seed a wrong greeting on purpose")
    base = git(repo, "rev-parse", "HEAD").strip()
    steps.append({"name": "seed", "commit": base, "at": now()})

    entry = enrollment(args.consent_by, base, broken)
    watch = watch_for(work, True, {})
    for reason in ("release", "daily"):
        if recorded(watch, entry, broken, steps, reason=reason) != "failure":
            sys.exit("the seeded failure was not detected")
    handoff = watch.proposal(entry, approved=lambda _incident: True)
    if not handoff or handoff["base_commit"] != base:
        sys.exit("the maintainer did not hand over the incident")
    steps.append({"name": "handoff", "incident": handoff["incident"], "at": now()})
    record = {"id": "repair_" + handoff["incident"].split(":")[-1][:8], "created_at": now(), "repository": REPOSITORY,
              "file": PATH, "base_commit": base, "incident": handoff["incident"], "consent_by": args.consent_by,
              "seeded": True, "work": str(work), "steps": steps, "state": "checking"}
    files.save(record)

    # LangReplay's approved evidence: the greeting to fix and a tool listing that must not change.
    first = observe(broken)
    cfg = Config(root=work)
    store, originals = Store(cfg.store_dir), []
    for key, role, text, expected in (("fix", "fix", first["text"], GOOD), ("listing", "guard", first["tools"], "hello")):
        trace = Trace(id=key, input={"case": key}, output=text)
        originals.append(trace)
        store.save_trace(trace)
        save_case(ReplayCase(key, role, trace=key, title=LABELS["case" if role == "fix" else "guard"],
                             criteria=[{"id": "output", "check": "contains", "value": expected, "approved_by": args.consent_by}],
                             evidence_hash=trace.evidence_hash()), cfg.cases_dir)
    pin = lm_replay.fixture_revision(cfg, "fix")
    ref = lambda *parts: gp_digest(json.dumps(parts, separators=(",", ":")))  # noqa: E731
    case = Case(handoff["incident"] if handoff["incident"].startswith("sha256:") else "sha256:" + handoff["incident"],
                REPOSITORY, base, (PATH,), "wrong_greeting", "isolated-stdio-oracle", pin, ref("case", "fix"),
                (ref("fix", "output"),), ((ref("case", "listing"), (ref("listing", "output"),)),))
    current = {"permit": None, "patch": "", "model": "fixture" if args.coder == "fixture" else "matrix-ai"}
    runs = {}

    def patched(patch: str) -> str:
        with tempfile.TemporaryDirectory(prefix="repair-apply-") as tmp:
            target = Path(tmp) / PATH
            target.parent.mkdir(parents=True)
            target.write_text(git(repo, "show", f"{base}:{PATH}"))
            workspace.apply_patch(Path(tmp), patch)
            return target.read_text()

    def watch_candidate(review, patch):
        report = observe(patched(patch) if patch else git(repo, "show", f"{base}:{PATH}"))
        labels = {"fixture_revision": pin, "base_commit": base, **({"patch_ref": gp_digest(patch)} if patch else {})}
        role = "candidate" if patch else "baseline"
        target = SimpleNamespace(config={}, name="hello-stdio", environment="test", run=lambda data, _context: TargetResult(
            output=report["text"] if data["case"] == "fix" else report["tools"]))
        runs[role] = replay(originals, target, store, role=role, build={"labels": labels})
        steps.append({"name": "observe " + role, "greeting": report["text"], "at": now()})
        return {"binding": review.binding, "patch_ref": gp_digest(patch) if patch else None,
                "environment": "isolated-hello", "isolated": True, "demo": False, "calls": report["calls_sent"],
                "verifier": review.verifier, "run_ref": ref("run", runs[role]), "result": report["result"]}

    def grant(review):
        expected = pipeline._repair_body({
            "evidence": {"case": {"id": review.case_id}, "failure": review.failure}, "org_id": "maintenance-fixture",
            "case_id": review.case_id, "attempt_id": review.incident[7:], "retries": 0, "plan": {"summary": ""},
            "repo_url": "https://github.com/" + review.repository, "ref": "ultimate", "scope": review.scope,
            "base_commit": review.base_commit,
        }, AgentRepairSettings(token="", secret="", org_id=None, repos=frozenset(), max_retries=0))
        expected["sandbox"] = {"provider": "matrixlab", "profile": "isolated-hello", "required": True}
        current["permit"] = Permit(binding(expected), pin, repo, base, 1, current["model"], sha("hello greeting test"))
        return Grant(review.binding, 1)

    def coder(_request, source):
        fixed = source.replace(SEEDED, GOOD) if args.coder == "fixture" else ask_model(source)[0]
        current["patch"] = diff(source, fixed)
        steps.append({"name": "propose", "coder": current["model"], "at": now()})
        return Candidate(current["patch"], current["model"], False, False)

    def validate(permit, patch):
        report = observe(patched(patch))
        return Result(permit, gp_digest(patch), sha(json.dumps([report["source_sha256"], report["text"]])),
                      report["result"] == "exact_greeting", 1)

    app = TestClient(scoped_app(work / "gitpilot.db", PilotPorts(lambda _request, _ref: current["permit"], coder, validate)))
    gate = RepairGate(work / "selfrepair.db", Ports(
        grant=grant, stopped=lambda _case: False, observe=watch_candidate, health=lambda: {"coder_demo": False},
        plan=lambda _case: {"steps": [{"files": [{"path": PATH, "action": "MODIFY"}]}]},
        preview=lambda body: RepairResponse.from_payload(app.post("/repair", json=body).json()),
        replay=lambda _case, patch_ref: lm_replay.export_verdict(
            cfg, store, case_id="fix", fixture_revision=pin, base_commit=base, patch_ref=patch_ref,
            baseline_id=runs["baseline"], candidate_id=runs["candidate"])))
    decision = gate.review(case)
    steps.append({"name": "gate", "outcome": decision.state, "at": now()})
    record.update(coder=current["model"], patch=current["patch"], patch_ref=decision.patch_ref,
                  state="waiting_approval" if decision.state == "eligible" else "blocked")
    files.save(record)
    print(json.dumps({k: record[k] for k in ("id", "state", "coder", "patch_ref")}, indent=2))
    print(record["patch"])
    return 0 if record["state"] == "waiting_approval" else 1


def finish(_args) -> int:
    from selfrepair.agent_repair import workspace

    files, done = Files(), 0
    for path in sorted(files.root.glob("repair_*.json")):
        record = json.loads(path.read_text())
        if record["state"] != "approved":
            continue
        if sha(record["patch"]) != record["patch_ref"] or record["decision"]["patch_ref"] != record["patch_ref"]:
            record["state"] = "blocked"
            files.save(record)
            print(f"{record['id']}: the approved patch changed, refused")
            continue
        work = Path(record["work"])
        repo = work / "hello-mcp"
        broken = git(repo, "show", f"{record['base_commit']}:{PATH}")
        git(repo, "checkout", "-q", "-B", "repair/approved", record["base_commit"])
        workspace.apply_patch(repo, record["patch"])
        git(repo, "commit", "-q", "-a", "-m", "Apply the approved repair")
        fixed = git(repo, "rev-parse", "HEAD").strip()
        entry = enrollment(record["consent_by"], record["base_commit"], broken)
        outcome = recorded(watch_for(work, True, {"revision": fixed}), entry, (repo / PATH).read_text(), record["steps"],
                           reason="recheck", revision=fixed)
        record.update(repaired_commit=fixed, state="repaired" if outcome == "closed" else "blocked",
                      matches_original=(repo / PATH).read_text() == (Path(need("MATRIX_HELLO_ROOT")) / PATH).read_text())
        files.save(record)
        done += 1
        print(json.dumps({k: record[k] for k in ("id", "state", "repaired_commit", "matches_original")}, indent=2))
    if not done:
        print("no approved repair is waiting")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    first = sub.add_parser("propose", help="seed, detect, propose and verify, then stop for a person")
    first.add_argument("--consent-by", required=True, help="the owner who allows checks of this private copy")
    first.add_argument("--coder", choices=["matrix-ai", "fixture"], default="matrix-ai")
    first.set_defaults(func=propose)
    sub.add_parser("finish", help="apply approved repairs to the private copy and check again").set_defaults(func=finish)
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
