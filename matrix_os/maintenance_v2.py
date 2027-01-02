"""Opt-in, single-call MCP calibration with durable receipts and independent proof.

A private journal belongs to one trusted tenant/workspace. Integration ports
are supplied by the operator. There is deliberately no fallback to plain Hive
submission, the host shell, a public verification page or a paid provider.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing, contextmanager
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Protocol

from .cognitive_kernel_v2 import CognitiveKernelV2, CognitiveRunV2
from .contracts import validate
from .finalize_v2 import CAPABILITY, VERIFIER, assess, check_candidate, instant, require
from .protocol_v2 import assert_transition
from .util import digest

# The only approved test target in this profile. No package is installed here.
HELLO_REVISION = "c80b16a581ae8f4114bbc55850c64e7faef2600f"


class BoundDriver(Protocol):
    """The driver must enforce the exact binding at execution, including the deadline."""

    identity: str

    def submit_bound(self, binding: dict, graph: dict) -> dict: ...
    def lookup(self, effect_key: str) -> dict | None: ...
    def status(self, job_id: str) -> dict: ...
    def cancel(self, job_id: str) -> None: ...
    def artifacts(self, job_id: str) -> list[dict]: ...


class IndependentVerifier(Protocol):
    identity: str

    def verify(self, binding: dict, receipt: dict, artifact: dict) -> dict: ...


def _utc() -> datetime:
    return datetime.now(timezone.utc)


class MaintenanceCoordinator:
    """Finish a compiled v2 run using authenticated, isolated pilot adapters."""

    def __init__(
        self, kernel: CognitiveKernelV2, journal: Path, *, tenant_id: str, workspace_id: str,
        verifier: IndependentVerifier, authorize: Callable[[dict], str], clock=_utc,
    ):
        require(tenant_id.strip() and workspace_id.strip(), "explicit scope required")
        self.scope = (tenant_id, workspace_id)
        self.kernel = kernel
        self.driver: BoundDriver = kernel.executor
        self.verifier = verifier
        self.authorize = authorize
        self.clock = clock
        self.journal = journal
        require(kernel.runtime is not None and callable(getattr(self.driver, "submit_bound", None)),
                "runtime and a binding-aware driver required")
        require(verifier.identity == VERIFIER and self.driver.identity.strip()
                and self.driver.identity != verifier.identity, "independent verifier required")
        with self._transaction() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS maintenance (
                tenant TEXT, workspace TEXT, run_id TEXT, budget_id TEXT, data TEXT NOT NULL,
                PRIMARY KEY (tenant, workspace, run_id),
                UNIQUE (tenant, workspace, budget_id)
            )""")

    @contextmanager
    def _transaction(self):
        # Serialize local state changes only. Never hold a database lock over I/O.
        with closing(sqlite3.connect(self.journal)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            yield db

    def _load(self, db, run_id):
        row = db.execute(
            "SELECT data FROM maintenance WHERE tenant=? AND workspace=? AND run_id=?",
            (*self.scope, run_id),
        ).fetchone()
        if row is None:
            raise KeyError("unknown maintenance run")
        state = json.loads(row[0])
        require(state["binding"]["worker"] == self.driver.identity, "different worker")
        return state

    def _save(self, db, state):
        db.execute(
            "UPDATE maintenance SET data=? WHERE tenant=? AND workspace=? AND run_id=?",
            (json.dumps(state, allow_nan=False), *self.scope, state["binding"]["run_id"]),
        )

    def read(self, run_id: str) -> dict:
        with self._transaction() as db:
            return self._load(db, run_id)

    def submit(self, prepared: CognitiveRunV2) -> dict:
        """Reserve a single dispatch. Reconcile ambiguous outcomes by key, never by retry."""
        run = deepcopy(prepared)
        check_candidate(run)
        policy, budget = run.policy_grant, run.budget_grant
        expires = instant(policy["expires_at"])
        now = self.clock()
        deadline = min(expires, now + timedelta(seconds=min(30, budget["max_runtime_seconds"])))
        binding = {
            "type": "matrix.task.v1", "task_id": run.plan["steps"][0]["step_id"],
            "attempt_id": "a1", "issued_at": now.isoformat(), "target_ref": "fixture://hello/stdio",
            "run_id": run.run_id, "trace_id": run.trace_id, "plan_id": run.plan["plan_id"],
            "plan_digest": digest(run.plan), "graph_id": run.work_graph["graph_id"],
            "graph_digest": digest(run.work_graph), "step_id": run.plan["steps"][0]["step_id"],
            "tenant_id": self.scope[0], "workspace_id": self.scope[1],
            "policy_ref": policy["grant_id"], "budget_ref": budget["grant_id"],
            "grants_digest": digest([policy, budget]), "deadline": deadline.isoformat(),
            "worker": self.driver.identity, "verifier": VERIFIER, "capability": CAPABILITY,
            "effect_key": digest([*self.scope, run.run_id, run.plan["steps"][0]["step_id"]]),
            "arguments": {}, "revision": HELLO_REVISION, "tool": "hello", "transport": "stdio",
            "sandbox_required": True, "max_mxu": 1, "max_tool_calls": 1, "max_tokens": 0,
        }

        def check_authority():
            require(self.authorize(deepcopy(binding)) == digest(binding), "missing scoped authorization")
            require(self.clock() < deadline, "expired grant or deadline")

        check_authority()
        # Persist intent before creating either external identifier. If creation
        # fails, keep the reservation for reconciliation instead of redispatching.
        state = {"binding": binding, "stage": "compiling", "cancel_requested": False}
        with self._transaction() as db:
            try:
                db.execute("INSERT INTO maintenance VALUES (?,?,?,?,?)",
                           (*self.scope, run.run_id, binding["budget_ref"], json.dumps(state)))
            except sqlite3.IntegrityError as exc:
                raise ValueError("occupied run or budget, reconcile instead") from exc

        workflow = self.kernel.runtime.create_workflow(
            trace_id=run.trace_id, plan_id=binding["plan_id"], graph_id=binding["graph_id"],
        )
        workflow_id = workflow.get("run_id") if isinstance(workflow, dict) else None
        require(isinstance(workflow_id, str) and workflow_id.strip(), "missing workflow receipt")
        with self._transaction() as db:
            state = self._load(db, run.run_id)
            state["workflow_id"] = workflow_id
            self._save(db, state)
        check_authority()
        with self._transaction() as db:
            state = self._load(db, run.run_id)
            if state["stage"] == "cancelled":
                return state
            assert_transition(state["stage"], "executing")
            state["stage"] = "executing"
            self._save(db, state)
        receipt = self.driver.submit_bound(deepcopy(binding), run.work_graph)
        state = self._receipt(run.run_id, receipt)
        return self.resume(run.run_id) if state["cancel_requested"] else state

    def _receipt(self, run_id, receipt):
        with self._transaction() as db:
            state = self._load(db, run_id)
            binding = state["binding"]
            require(isinstance(receipt, dict) and isinstance(receipt.get("run_id"), str)
                    and receipt["run_id"].strip() and receipt.get("binding_digest") == digest(binding),
                    "unbound driver receipt")
            record = {"run_id": receipt["run_id"], "binding_digest": receipt["binding_digest"]}
            require(state.get("receipt", record) == record, "conflicting driver receipt")
            state["receipt"] = record
            self._save(db, state)
            return state

    def cancel(self, run_id: str) -> dict:
        """Fence local advancement immediately. Require a remote terminal receipt for usage."""
        with self._transaction() as db:
            state = self._load(db, run_id)
            if "result" in state:
                return state
            state["cancel_requested"] = True
            if state["stage"] == "compiling":
                self._finish(state, "cancelled", 0)
            self._save(db, state)
        return self.resume(run_id)

    def resume(self, run_id: str) -> dict:
        """Redelivery reads the durable decision. Missing receipts stay unresolved."""
        state = self.read(run_id)
        if "result" in state or state["stage"] == "compiling":
            return state
        binding = state["binding"]
        if "receipt" not in state:
            receipt = self.driver.lookup(binding["effect_key"])
            if receipt is None:
                return state
            state = self._receipt(run_id, receipt)
        if "result" in state:
            return state
        job = state["receipt"]["run_id"]
        if state["cancel_requested"]:
            self.driver.cancel(job)
        status = self.driver.status(job)
        require(isinstance(status, dict) and status.get("run_id") == job
                and status.get("binding_digest") == digest(binding),
                "wrong driver status")
        if status.get("status") in {"pending", "running"}:
            return state
        require(status.get("status") in {"completed", "failed", "cancelled"}, "unknown driver status")
        calls = status.get("tool_calls")
        require(type(calls) is int and calls in (0, 1)
                and (status["status"] != "completed" or calls == 1), "usage needs reconciliation")

        verdict = "cancelled" if status["status"] == "cancelled" else "fail"
        evidence = None
        if status["status"] == "completed" and not state["cancel_requested"]:
            artifacts = self.driver.artifacts(job)
            verdict = "uncertain"
            if isinstance(artifacts, list) and len(artifacts) == 1 and isinstance(artifacts[0], dict):
                proof = self.verifier.verify(deepcopy(binding), dict(state["receipt"]), deepcopy(artifacts[0]))
                try:
                    verdict = assess(binding, state["receipt"], artifacts[0], proof, self.clock())
                    if verdict == "pass":
                        # Only the checked fields survive, never arbitrary metrics,
                        # provenance extensions or the worker's response body.
                        evidence = {
                            "digest": digest(proof), "verified_at": proof["created_at"],
                            "steps": proof["step_evidence"], "reviews": proof["independent_reviews"],
                        }
                except ValueError:
                    # An invalid proof is a recorded non-pass, never a successful side effect.
                    verdict = "uncertain"
        with self._transaction() as db:
            # Late proof cannot win over a stop or settle a second time.
            current = self._load(db, run_id)
            if "result" not in current:
                if current["cancel_requested"]:
                    verdict, evidence = "cancelled", None
                elif verdict == "pass" and self.clock() >= instant(binding["deadline"]):
                    verdict, evidence = "uncertain", None
                self._finish(current, verdict, calls, evidence)
                self._save(db, current)
            return current

    def _finish(self, state, verdict, calls, evidence=None):
        binding = state["binding"]
        passed = verdict == "pass"
        path = (["cancelled"] if verdict == "cancelled" else
                ["verifying", "evaluating"] + (["learning", "completed"] if passed else ["failed"]))
        for target in path:
            assert_transition(state["stage"], target)
            state["stage"] = target
        report = validate("eval-report", {
            "report_id": binding["effect_key"], "suite": "lm-001-hello", "total": 1,
            "passed": int(passed), "failed": int(not passed),
            "cases": [{"name": CAPABILITY, "actual_status": verdict, "passed": passed}],
        })
        # One durable outcome per reservation. A separate integration can deliver
        # the settlement and redacted episode using the same stable effect key.
        state["result"] = {
            "verdict": verdict, "evidence": evidence, "evaluation": report,
            "settlement": {"budget_ref": binding["budget_ref"], "tool_calls": calls,
                           "used_mxu": calls, "released_mxu": 1 - calls, "tokens": 0},
            "episode": validate("memory-event", {
                "event_id": binding["effect_key"], "type": "episodic", "scope": digest(self.scope),
                "content": verdict, "source": "lm-001-calibration", "timestamp": self.clock().isoformat(),
            }),
        }

    def calibration_status(self, run_id: str) -> dict:
        """LM-014 read projection. Never turn fixture data into a release claim."""
        state = self.read(run_id)
        return {
            "revision": state["binding"]["revision"], "transport": "stdio",
            "calibration": state.get("result", {}).get("verdict", "pending"),
            "publication_eligible": False,
        }

    def review(self, run_id: str, *, reviewer: str, accepted: bool) -> dict:
        """Record a trusted operator's decision. Calibration never authorizes publication."""
        with self._transaction() as db:
            state = self._load(db, run_id)
            require("result" in state and "review" not in state, "review unavailable")
            require(reviewer.strip() and reviewer not in {VERIFIER, self.driver.identity},
                    "separate reviewer required")
            require(type(accepted) is bool and (not accepted or state["result"]["verdict"] == "pass"),
                    "cannot accept incomplete evidence")
            state["review"] = {"reviewer": reviewer, "accepted": accepted,
                               "evidence_digest": (state["result"]["evidence"] or {}).get("digest")}
            self._save(db, state)
            return state
