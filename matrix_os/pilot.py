"""Opt-in entry point for one approved, isolated hello-v1 run.

Off unless MATRIX_PILOT=1. Matrix OS stays the only component that advances
the run. Every other decision is taken by the service that owns it, reached
over authenticated loopback HTTP:

    Guardian     policy grant, reviewer record, exact task authorization
    Treasury     one reserved unit: attach, check, settle or release
    Architect    graph compiled and re-verified under the policy grant
    Runtime      durable workflow record
    Hive driver  admission of the single bound task
    MatrixLab    the isolated call and the independent evidence

The plan is a fixed profile, not model output. A person starts each run and a
person accepts or rejects its result. A pass is calibration only and never
makes a release publishable.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import time
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict
from urllib.parse import urlsplit

from . import brain_monitor
from .adapters.http import HttpArchitect, HttpGuardian, HttpRuntime, HttpService, HttpTreasury
from .cognitive_kernel_v2 import CognitiveKernelV2
from .config import Config
from .contracts import validate
from .finalize_v2 import CAPABILITY, CRITERION, VERIFIER
from .http_client import ServiceError
from .maintenance_v2 import HELLO_REVISION, MaintenanceCoordinator
from .util import digest, new_id, utc_now, work_dir

PROFILE = "hello-v1"
GOAL = "Check the pinned hello server"
SERVICES = ("guardian", "treasury", "architect", "runtime", "hive", "matrixlab")
LOOPBACK = ("127.0.0.1", "localhost", "::1")


class PilotError(RuntimeError):
    """The pilot is off, misconfigured or was refused. Nothing was dispatched."""


def enabled(env=None) -> bool:
    return (os.environ if env is None else env).get("MATRIX_PILOT") == "1"


@dataclass(frozen=True)
class PilotSettings:
    urls: Dict[str, str]
    tokens: Dict[str, str]
    tenant: str
    workspace: str
    worker: str
    directory: Path

    @classmethod
    def load(cls, env=None) -> "PilotSettings":
        env = dict(os.environ if env is None else env)
        if not enabled(env):
            raise PilotError("the pilot is off: set MATRIX_PILOT=1 to enable it")
        config = Config.load(env)
        shared = env.get("MATRIX_PILOT_TOKEN", "")
        urls, tokens = {}, {}
        for name in SERVICES:
            url = config.services.get(name, "")
            parts = urlsplit(url)
            if parts.scheme != "http" or parts.hostname not in LOOPBACK:
                raise PilotError(f"the pilot needs a loopback http URL for {name}")
            urls[name] = url.rstrip("/")
            tokens[name] = env.get(f"MATRIX_PILOT_{name.upper()}_TOKEN", shared)
            if len(tokens[name]) < 24:
                raise PilotError(f"no usable token for {name}")
        values = []
        for key in ("MATRIX_PILOT_TENANT", "MATRIX_PILOT_WORKSPACE", "MATRIX_PILOT_WORKER_ID"):
            value = env.get(key, "").strip()
            if not value:
                raise PilotError(f"{key} is required")
            values.append(value)
        directory = Path(env.get("MATRIX_PILOT_DIR") or work_dir() / ".matrix" / "pilot")
        return cls(urls, tokens, *values, directory)


def plan_for(plan_id: str) -> dict:
    """The only plan this entry point can run."""
    return {
        "schema_version": "2.0", "plan_id": plan_id, "goal": GOAL,
        "strategy": "one isolated tool call", "uncertainty": 0,
        "steps": [{"step_id": "s1", "objective": "Invoke hello with {}", "capability": CAPABILITY,
                   "risk": "low", "success_criteria": [CRITERION], "verifiers": [VERIFIER]}],
    }


@dataclass
class Session:
    """Identifiers of one run that the services use to find their own records."""
    logical_run: str = field(default_factory=lambda: new_id("lr"))
    key: str = field(default_factory=lambda: new_id("ik"))
    policy_grant: str = ""
    reviewer: str = ""


@dataclass
class _Port(HttpService):
    session: Session | None = None

    def _headers(self) -> Dict[str, str]:
        return {**super()._headers(), "X-Matrix-Profile": PROFILE}


class _Planner:
    def __init__(self):
        self.plan_id = new_id("plan")

    def plan(self, goal, context=None, capabilities=None):
        if goal != GOAL:
            raise PilotError("only the pinned hello check can be planned here")
        return validate("plan-ir-v2", plan_for(self.plan_id))


class _NoContext:
    @staticmethod
    def retrieve(query, **_):
        return []


class _Guardian(_Port, HttpGuardian):
    def evaluate(self, plan):
        grant = validate("policy-grant", self.post("/v1/evaluate", {"plan": plan}))
        if grant["decision"] == "require_human_approval":
            # The person who started the run is the reviewer Guardian records.
            grant = validate("policy-grant", self.post(
                f"/v1/pilot/grants/{grant['grant_id']}/approve",
                {"plan": plan, "reviewer": self.session.reviewer}))
        self.session.policy_grant = grant["grant_id"]
        return grant

    def authorize(self, task, budget):
        return self.post("/v1/pilot/authorize", {"task": task, "budget": budget})["binding_digest"]

    def revoke(self, grant_id):
        return self.post(f"/v1/pilot/grants/{grant_id}/revoke", {})


class _Treasury(_Port, HttpTreasury):
    def _headers(self):
        return {**super()._headers(), "X-Matrix-Logical-Run": self.session.logical_run,
                "Idempotency-Key": self.session.key}

    def attach(self, run_id):
        return self.post("/v1/pilot/reservation/attach", {"os_run": run_id})

    def check(self, task):
        return self.post("/v1/pilot/reservation/check", {"task": task})["binding_digest"]

    def settle(self, task, tool_calls):
        return self.post("/v1/pilot/reservation/settle", {"task": task, "tool_calls": tool_calls})

    def release(self):
        return self.post("/v1/pilot/reservation/cancel", {})["receipt"]

    def inspect(self):
        return self.get("/v1/pilot/reservation")


class _Architect(_Port, HttpArchitect):
    def _headers(self):
        return {**super()._headers(), "X-Matrix-Policy-Grant": self.session.policy_grant}

    def verify(self, plan, graph):
        return self.post("/v2/pilot/verify", {"plan": plan, "graph": graph})["graph_digest"]


class _Runtime(HttpRuntime):
    def record(self, workflow_id, seq, target, event_id, payload):
        """Append one transition. The event ID makes a replay return the first receipt."""
        headers = {**self._headers(), "X-Matrix-Event-ID": event_id, "X-Matrix-Expected-Seq": str(seq)}
        from .http_client import post_json
        return post_json(f"{self.base_url}/v1/workflows/{workflow_id}/transition",
                         {"target": target, "checkpoint": "", "event_type": "matrix_os_pilot",
                          "payload": payload}, timeout=self.timeout, headers=headers, retries=0)


class _Driver(_Port):
    """The five-call worker port over HTTP. It carries no authority of its own."""

    def __init__(self, url, token, session, identity):
        super().__init__("hive", url, token, timeout=40.0, session=session)
        self.identity = identity

    def submit_bound(self, binding, graph):
        return self.post("/v1/pilot/runs", {"binding": binding, "graph": graph, "reservation": {
            "logical_run": self.session.logical_run, "key": self.session.key}})

    def lookup(self, effect_key):
        return self.post("/v1/pilot/lookup", {"effect_key": effect_key})["receipt"]

    def status(self, job_id):
        return self.get(f"/runs/{job_id}")

    def cancel(self, job_id):
        self.post(f"/runs/{job_id}/cancel", {})

    def artifacts(self, job_id):
        return self.get(f"/runs/{job_id}/artifacts")


class _Verifier(HttpService):
    identity = VERIFIER

    def verify(self, binding, receipt, artifact):
        return self.post("/hello/verify", {"task": binding, "receipt": receipt, "artifact": artifact})


class Store:
    """Pilot records next to the coordinator journal. Private operational data."""

    def __init__(self, directory: Path):
        directory.mkdir(parents=True, exist_ok=True)
        os.chmod(directory, 0o700)
        self.path = directory / "pilot.db"
        self.journal = directory / "journal.db"
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS pilot_runs("
                       "run_id TEXT PRIMARY KEY, created TEXT NOT NULL, data TEXT NOT NULL)")

    def save(self, record):
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            db.execute("INSERT INTO pilot_runs VALUES (?,?,?) ON CONFLICT(run_id) DO UPDATE SET data=excluded.data",
                       (record["run_id"], record["created_at"], json.dumps(record)))

    def read(self, run_id):
        with closing(sqlite3.connect(self.path, timeout=10)) as db:
            row = db.execute("SELECT data FROM pilot_runs WHERE run_id=?", (run_id,)).fetchone()
        if row is None:
            raise KeyError("unknown pilot run")
        return json.loads(row[0])

    def recent(self, limit=20):
        with closing(sqlite3.connect(self.path, timeout=10)) as db:
            rows = db.execute("SELECT data FROM pilot_runs ORDER BY created DESC LIMIT ?", (limit,)).fetchall()
        return [json.loads(row[0]) for row in rows]


class Pilot:
    """Start, recover and review runs of the pinned hello check."""

    def __init__(self, settings: PilotSettings | None = None, *, sleep=time.sleep):
        self.settings = settings or PilotSettings.load()
        self.store = Store(self.settings.directory)
        self.sleep = sleep

    def describe(self) -> dict:
        """What a person approves before starting a run."""
        return {"profile": PROFILE, "goal": GOAL, "tool": "hello", "arguments": {}, "transport": "stdio",
                "revision": HELLO_REVISION, "capability": CAPABILITY, "criterion": CRITERION,
                "limits": {"tool_calls": 1, "tokens": 0, "mxu": 1, "seconds": 30},
                "sandbox": "network-isolated", "verifier": VERIFIER,
                "tenant": self.settings.tenant, "workspace": self.settings.workspace}

    def _ports(self, session: Session):
        s = self.settings
        make = lambda cls, name: cls(name, s.urls[name], s.tokens[name], session=session)  # noqa: E731
        guardian, treasury = make(_Guardian, "guardian"), make(_Treasury, "treasury")
        architect = make(_Architect, "architect")
        runtime = _Runtime("runtime", s.urls["runtime"], s.tokens["runtime"])
        driver = _Driver(s.urls["hive"], s.tokens["hive"], session, s.worker)
        verifier = _Verifier("matrixlab", s.urls["matrixlab"], s.tokens["matrixlab"])
        return guardian, treasury, architect, runtime, driver, verifier

    def _coordinator(self, session, planner=None, authorize=None):
        guardian, treasury, architect, runtime, driver, verifier = self._ports(session)
        kernel = CognitiveKernelV2(Config(services=dict(self.settings.urls)), ai=planner or _Planner(),
                                   guardian=guardian, treasury=treasury, context=_NoContext(),
                                   architect=architect, runtime=runtime, executor=driver)
        refuse = lambda _task: ""  # noqa: E731
        coordinator = MaintenanceCoordinator(
            kernel, self.store.journal, tenant_id=self.settings.tenant,
            workspace_id=self.settings.workspace, verifier=verifier, authorize=authorize or refuse)
        return kernel, coordinator, (guardian, treasury, architect, runtime)

    def start(self, reviewer: str) -> dict:
        """Run the check once. `reviewer` is the authenticated person who asked for it."""
        if not isinstance(reviewer, str) or not reviewer.strip() or reviewer in (VERIFIER, self.settings.worker):
            raise PilotError("a named human reviewer is required")
        session = Session(reviewer=reviewer)
        steps, started = [], time.time_ns()

        def step(name, began, ok=True, **detail):
            steps.append({"name": name, "started": began, "ended": time.time_ns(), "ok": ok, **detail})

        record = {"created_at": utc_now(), "requested_by": reviewer, "profile": PROFILE,
                  "session": {"logical_run": session.logical_run, "key": session.key}, "steps": steps}
        kernel, _, (guardian, treasury, architect, runtime) = self._coordinator(session)
        began = time.time_ns()
        try:
            run = kernel.prepare(GOAL, scope="/pilot")
        except (ServiceError, ValueError) as exc:
            raise PilotError("a service refused while preparing the run") from exc
        step("prepare", began, run.status == "compiled", status=run.status)
        record.update(run_id=run.run_id, trace_id=run.trace_id, status=run.status,
                      policy_ref=session.policy_grant, plan_id=run.plan.get("plan_id", ""))
        if run.status != "compiled":
            record.update(verdict="blocked", needs_reconciliation=False)
            return self._finish(record, started)
        record["budget_ref"] = run.budget_grant["grant_id"]
        checks = []

        def authorize(task):
            began = time.time_ns()
            try:
                if not checks:
                    treasury.attach(run.run_id)
                    architect.verify(run.plan, run.work_graph)
                policy = guardian.authorize(task, run.budget_grant)
                budget = treasury.check(task)
            except ServiceError:
                step("authorize", began, False)
                return ""
            checks.append(policy)
            step("authorize", began, policy == budget)
            return policy if policy == budget else ""

        _, coordinator, _ = self._coordinator(session, authorize=authorize)
        began = time.time_ns()
        try:
            state = coordinator.submit(run)
            step("dispatch", began, job=state.get("receipt", {}).get("run_id", ""))
        except (ServiceError, ValueError) as exc:
            step("dispatch", began, False, error=type(exc).__name__)
        return self._settle(record, session, started)

    def _settle(self, record, session, started=None, rounds=70):
        """Poll to a decision, then reconcile the unit and the workflow record."""
        _, coordinator, (guardian, treasury, _architect, runtime) = self._coordinator(session)
        steps = record["steps"]
        began = time.time_ns()
        try:
            state = coordinator.read(record["run_id"])
        except KeyError:
            # Refused before anything was reserved in the journal. Release the unit.
            record.update(verdict="blocked", needs_reconciliation=False)
            try:
                record["settlement"] = treasury.release()
            except ServiceError:
                record["needs_reconciliation"] = True
            return self._finish(record, started)
        limit = datetime.fromisoformat(state["binding"]["deadline"]) + timedelta(seconds=3)
        for _ in range(rounds):
            try:
                state = coordinator.resume(record["run_id"])
            except (ServiceError, ValueError) as exc:
                steps.append({"name": "verify", "started": began, "ended": time.time_ns(), "ok": False,
                              "error": type(exc).__name__})
                break
            if "result" in state or datetime.now(timezone.utc) > limit:
                break
            self.sleep(0.5)
        result = state.get("result")
        record.update(stage=state["stage"], workflow_id=state.get("workflow_id", ""),
                      job_id=state.get("receipt", {}).get("run_id", ""),
                      deadline=state["binding"]["deadline"])
        if not result:
            record.update(verdict="unresolved", needs_reconciliation=True)
            return self._finish(record, started)
        steps.append({"name": "verify", "started": began, "ended": time.time_ns(),
                      "ok": result["verdict"] == "pass", "verdict": result["verdict"]})
        calls = result["settlement"]["tool_calls"]
        record.update(verdict=result["verdict"], needs_reconciliation=False,
                      evidence=result["evidence"], local_settlement=result["settlement"],
                      calibration=coordinator.calibration_status(record["run_id"]))
        began = time.time_ns()
        try:
            record["settlement"] = (treasury.settle(state["binding"], calls) if state.get("receipt")
                                    else treasury.release())
            ok = record["settlement"] is not None
        except ServiceError:
            # A job that ended before admission never claimed the unit: release it instead.
            try:
                record["settlement"] = treasury.release() if calls == 0 else None
            except ServiceError:
                record["settlement"] = None
            ok = record["settlement"] is not None
        record["needs_reconciliation"] = not ok
        steps.append({"name": "settle", "started": began, "ended": time.time_ns(), "ok": ok})
        if record.get("workflow_id") and "workflow" not in record:
            target = "completed" if result["verdict"] == "pass" else "failed"
            path = [("running", 1), ("verifying", 2), (target, 3)]
            try:
                for name, seq in path:
                    runtime.record(record["workflow_id"], seq, name, f"{record['run_id']}:{name}",
                                   {"verdict": result["verdict"]} if name == target else {})
                record["workflow"] = target
            except ServiceError:
                record["workflow"] = "not recorded"
        if result["verdict"] != "pass" and record.get("policy_ref"):
            try:
                guardian.revoke(record["policy_ref"])
            except ServiceError:
                pass
        return self._finish(record, started)

    def _finish(self, record, started=None):
        record["updated_at"] = utc_now()
        self.store.save(record)
        if started is not None:
            brain_monitor.record_run(record, started, time.time_ns())
        return record

    def resume(self, run_id: str) -> dict:
        """Continue after a restart. Nothing is dispatched again."""
        record = self.store.read(run_id)
        if record.get("verdict") not in (None, "unresolved"):
            return record
        session = Session(logical_run=record["session"]["logical_run"], key=record["session"]["key"],
                          policy_grant=record.get("policy_ref", ""))
        return self._settle(record, session, rounds=4)

    def review(self, run_id: str, *, reviewer: str, accepted: bool) -> dict:
        """Record one person's decision on a finished run. It never publishes anything."""
        record = self.store.read(run_id)
        session = Session(logical_run=record["session"]["logical_run"], key=record["session"]["key"],
                          policy_grant=record.get("policy_ref", ""))
        _, coordinator, _ = self._coordinator(session)
        try:
            state = coordinator.review(run_id, reviewer=reviewer, accepted=accepted)
        except (KeyError, ValueError) as exc:
            raise PilotError(str(exc)) from exc
        record["review"] = dict(state["review"], reviewed_at=utc_now())
        started = time.time_ns()
        record["steps"].append({"name": "review", "started": started, "ended": started + 1,
                                "ok": accepted, "accepted": accepted})
        return self._finish(record, started)

    def runs(self, limit=20) -> list:
        return self.store.recent(limit)

    def _repair_path(self, repair_id: str) -> Path:
        if not re.fullmatch(r"repair_[0-9a-f]{8}", repair_id):
            raise KeyError("unknown repair")
        return self.settings.directory / "repairs" / f"{repair_id}.json"

    def repairs(self) -> list:
        """Repairs proposed by scripts/repair_demo.py, newest first."""
        folder = self.settings.directory / "repairs"
        found = [json.loads(p.read_text()) for p in folder.glob("repair_*.json")] if folder.is_dir() else []
        return sorted(found, key=lambda r: r["created_at"], reverse=True)[:20]

    def decide_repair(self, repair_id: str, *, reviewer: str, accepted: bool, patch_ref: str) -> dict:
        """Record one person's decision on exactly the patch they were shown. It applies nothing."""
        path = self._repair_path(repair_id)
        if not path.is_file():
            raise KeyError("unknown repair")
        record = json.loads(path.read_text())
        if record["state"] != "waiting_approval":
            raise PilotError("this repair is not waiting for a decision")
        shown = "sha256:" + hashlib.sha256(record["patch"].encode()).hexdigest()
        if patch_ref != record["patch_ref"] or shown != record["patch_ref"]:
            raise PilotError("the patch changed since it was verified")
        if not reviewer.strip() or reviewer in (VERIFIER, self.settings.worker):
            raise PilotError("a named human reviewer is required")
        record["decision"] = {"reviewer": reviewer, "accepted": accepted, "patch_ref": patch_ref,
                              "decided_at": utc_now()}
        record["state"] = "approved" if accepted else "rejected"
        draft = path.with_suffix(".tmp")
        draft.write_text(json.dumps(record, indent=2))
        os.chmod(draft, 0o600)
        draft.replace(path)
        return record

    def export(self, run_id: str) -> dict:
        """A reviewer-accepted pass as a calibration record for a separate importer."""
        record = self.store.read(run_id)
        review = record.get("review") or {}
        if record.get("verdict") != "pass" or review.get("accepted") is not True:
            raise PilotError("only an accepted pass can be exported")
        body = {"kind": "matrix.calibration.v1", "profile": PROFILE, "revision": HELLO_REVISION,
                "transport": "stdio", "run_id": record["run_id"], "trace_id": record["trace_id"],
                "verdict": "pass", "verified_at": record["evidence"]["verified_at"],
                "evidence_digest": record["evidence"]["digest"], "verifier": VERIFIER,
                "reviewer": review["reviewer"], "reviewed_at": review["reviewed_at"],
                "publication_eligible": False}
        return dict(body, digest=digest(body))

