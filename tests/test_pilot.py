"""The opt-in hello-v1 entry point against stand-in services, and its operator API."""
import hashlib
import json
import os
import subprocess
import threading
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from matrix_os import brain_monitor
from matrix_os import pilot as pilot_module
from matrix_os.brain_server import Identities, Ledger, make_server
from matrix_os.finalize_v2 import CRITERION, VERIFIER
from matrix_os.http_client import ServiceError
from matrix_os.maintenance_v2 import HELLO_REVISION
from matrix_os.pilot import Pilot, PilotError, PilotSettings, plan_for
from matrix_os.util import digest

TEXT = "Hello, stdio World!"
TOKEN = "t" * 40


def env(tmp_path, **extra):
    return {"MATRIX_PILOT": "1", "MATRIX_PILOT_TOKEN": TOKEN, "MATRIX_PILOT_TENANT": "tenant",
            "MATRIX_PILOT_WORKSPACE": "work", "MATRIX_PILOT_WORKER_ID": "pilot-worker",
            "MATRIX_PILOT_DIR": str(tmp_path / "pilot"), "MATRIX_GUARDIAN_URL": "http://127.0.0.1:1",
            "MATRIX_TREASURY_URL": "http://127.0.0.1:2", "MATRIX_ARCHITECT_URL": "http://127.0.0.1:3",
            "MATRIX_RUNTIME_URL": "http://127.0.0.1:4", "MATRIX_HIVE_DRIVER_URL": "http://127.0.0.1:5",
            "MATRIXLAB_URL": "http://127.0.0.1:6", **extra}


class World:
    """Six services in one object. Each records what it was asked."""

    def __init__(self):
        self.calls, self.jobs, self.transitions = [], {}, []
        self.fault, self.settled, self.released, self.revoked = "", 0, 0, 0
        self.approved_by = None

    def post(self, url, payload, *, timeout=30.0, headers=None, retries=2, backoff=0.5):
        assert headers["Authorization"] == f"Bearer {TOKEN}"
        port, path = url.split("127.0.0.1:")[1].split("/", 1)
        self.calls.append((port, path))
        return getattr(self, "s" + port)(path, payload, headers)

    def get(self, url, *, timeout=10.0, headers=None):
        return self.post(url, None, headers=headers)

    def s1(self, path, body, headers):
        assert headers["X-Matrix-Profile"] == "hello-v1"
        if path == "v1/evaluate":
            if self.fault == "denied":
                return {"grant_id": "pg1", "plan_id": body["plan"]["plan_id"], "decision": "deny",
                        "allowed_capabilities": [], "expires_at": self.expiry()}
            self.grant = {"grant_id": "pg1", "plan_id": body["plan"]["plan_id"],
                          "decision": "require_human_approval", "allowed_capabilities": [],
                          "expires_at": self.expiry()}
            return dict(self.grant)
        if path == "v1/pilot/grants/pg1/approve":
            self.approved_by = body["reviewer"]
            self.grant.update(decision="require_sandbox", allowed_capabilities=["mcp.hello.read"])
            return dict(self.grant)
        if path == "v1/pilot/grants/pg1/revoke":
            self.revoked += 1
            return {"revoked": True}
        assert path == "v1/pilot/authorize"
        if self.fault == "unauthorized":
            raise ServiceError("403")
        return {"binding_digest": digest(body["task"])}

    @staticmethod
    def expiry():
        return (datetime.now(timezone.utc) + timedelta(seconds=60)).isoformat()

    def s2(self, path, body, headers):
        assert headers["X-Matrix-Logical-Run"].startswith("lr_") and headers["Idempotency-Key"].startswith("ik_")
        if path == "v1/budget/grant":
            return {"grant_id": "bg1", "plan_id": body["plan"]["plan_id"], "max_mxu": 1, "max_tokens": 0,
                    "max_runtime_seconds": 30, "hard_stop": True, "limits": {"max_tool_calls": 1}}
        if path.endswith("/attach"):
            return {"attached": True}
        if path.endswith("/check"):
            return {"binding_digest": "sha256:other" if self.fault == "budget" else digest(body["task"])}
        if path.endswith("/settle"):
            self.settled += 1
            if self.fault == "settle":
                raise ServiceError("timeout")
            return {"tool_calls": body["tool_calls"]}
        assert path.endswith("/cancel")
        self.released += 1
        return {"receipt": {"tool_calls": 0}}

    def s3(self, path, body, headers):
        assert headers["X-Matrix-Policy-Grant"] == "pg1"
        step = body["plan"]["steps"][0]
        graph = {"schema_version": "1.0", "graph_id": "g1", "plan_id": body["plan"]["plan_id"],
                 "goal": body["plan"]["goal"],
                 "nodes": [{"node_id": step["step_id"], "kind": "capability", "capability": step["capability"],
                            "objective": step["objective"], "depends_on": [], "risk": "low",
                            "proof": {"success_criteria": step["success_criteria"], "verifiers": step["verifiers"]}}],
                 "execution_policy": {"authority": "matrix-os", "requires_policy_grant": True,
                                      "requires_budget_grant": True, "verification_required": True}}
        if path == "v2/compile":
            return graph
        assert path == "v2/pilot/verify" and body["graph"] == graph
        return {"graph_digest": digest(graph)}

    def s4(self, path, body, headers):
        if path == "v1/workflows":
            return {"run_id": "wf1"}
        self.transitions.append((body["target"], headers["X-Matrix-Expected-Seq"]))
        return {"run": {}}

    def s5(self, path, body, headers):
        if path == "v1/pilot/runs":
            binding = body["binding"]
            receipt = {"run_id": "bnd_1", "binding_digest": digest(binding)}
            self.jobs[binding["effect_key"]] = receipt
            if self.fault == "lost reply":
                raise ServiceError("connection reset")
            return receipt
        if path == "v1/pilot/lookup":
            return {"receipt": self.jobs.get(body["effect_key"])}
        if path == "runs/bnd_1":
            receipt = next(iter(self.jobs.values()))
            status = "pending" if self.fault == "stuck" else "completed"
            return dict(receipt, status=status, tool_calls=None if status == "pending" else 1)
        assert path == "runs/bnd_1/artifacts"
        return [{"ref": "fixture://hello/response", "text": TEXT, "digest": digest(TEXT)}]

    def s6(self, path, body, headers):
        assert path == "hello/verify"
        task, verdict = body["task"], "fail" if self.fault == "wrong greeting" else "pass"
        return {"schema_version": "2.0", "run_id": task["run_id"], "plan_id": task["plan_id"],
                "created_at": datetime.now(timezone.utc).isoformat(),
                "status": "passed" if verdict == "pass" else "failed", "verdict": verdict,
                "step_evidence": [{"step_id": task["step_id"],
                                   "checks": [{"criterion": CRITERION, "verifier": VERIFIER, "result": verdict}],
                                   "artifacts": [{"ref": "fixture://hello/response", "digest": digest(TEXT)}]}],
                "independent_reviews": [{"reviewer": VERIFIER, "verdict": verdict}],
                "provenance": {**{k: task[k] for k in ("plan_digest", "revision", "tenant_id", "workspace_id",
                                                       "effect_key")},
                               "binding_digest": body["receipt"]["binding_digest"],
                               "hive_run_id": body["receipt"]["run_id"]}}


@pytest.fixture
def world(monkeypatch):
    world = World()
    for module in ("matrix_os.adapters.http", "matrix_os.http_client"):
        monkeypatch.setattr(module + ".post_json", world.post)
    monkeypatch.setattr("matrix_os.adapters.http.get_json", world.get)
    for key in ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"):
        monkeypatch.delenv(key, raising=False)
    return world


def pilot_for(tmp_path, **extra):
    return Pilot(PilotSettings.load(env(tmp_path, **extra)), sleep=lambda _s: None)


def test_off_by_default_and_loopback_only(tmp_path):
    with pytest.raises(PilotError):
        PilotSettings.load({})
    for bad in ("https://guardian.example.com", "http://10.0.0.5:80", ""):
        with pytest.raises(PilotError):
            PilotSettings.load(env(tmp_path, MATRIX_GUARDIAN_URL=bad))
    with pytest.raises(PilotError):
        PilotSettings.load(env(tmp_path, MATRIX_PILOT_TOKEN="short"))


def test_one_approved_call_passes_and_settles(tmp_path, world):
    record = pilot_for(tmp_path).start("owner")
    assert (record["verdict"], record["stage"], record["needs_reconciliation"]) == ("pass", "completed", False)
    assert world.approved_by == "owner"
    assert (world.settled, world.released, world.revoked) == (1, 0, 0)
    assert world.transitions == [("running", "1"), ("verifying", "2"), ("completed", "3")]
    assert record["calibration"]["publication_eligible"] is False
    assert world.calls.count(("5", "v1/pilot/runs")) == 1
    assert world.calls.count(("1", "v1/pilot/authorize")) == 2   # before and after the workflow exists
    assert [s["name"] for s in record["steps"]] == ["prepare", "authorize", "authorize", "dispatch", "verify", "settle"]


@pytest.mark.parametrize("fault", ["denied", "unauthorized", "budget"])
def test_refusals_never_reach_the_worker(tmp_path, world, fault):
    world.fault = fault
    record = pilot_for(tmp_path).start("owner")
    assert record["verdict"] == "blocked" and record["needs_reconciliation"] is False
    assert ("5", "v1/pilot/runs") not in world.calls and world.settled == 0
    assert world.released == (0 if fault == "denied" else 1)


def test_lost_reply_is_recovered_without_a_second_call(tmp_path, world):
    world.fault = "lost reply"
    record = pilot_for(tmp_path).start("owner")
    assert record["verdict"] == "pass" and world.calls.count(("5", "v1/pilot/runs")) == 1


def test_wrong_greeting_fails_and_revokes_the_grant(tmp_path, world):
    world.fault = "wrong greeting"
    pilot = pilot_for(tmp_path)
    record = pilot.start("owner")
    assert record["verdict"] == "fail" and world.revoked == 1 and world.settled == 1
    assert world.transitions[-1] == ("failed", "3")
    with pytest.raises(PilotError):
        pilot.review(record["run_id"], reviewer="owner", accepted=True)
    with pytest.raises(PilotError):
        pilot.export(record["run_id"])


def test_unknown_outcome_stays_open_and_resumes(tmp_path, world):
    world.fault = "stuck"
    pilot = pilot_for(tmp_path)
    record = pilot.start("owner")
    assert record["verdict"] == "unresolved" and record["needs_reconciliation"] is True
    assert world.settled == world.released == 0   # never reported as zero usage
    world.fault = ""
    resumed = pilot_for(tmp_path).resume(record["run_id"])   # a new process
    assert resumed["verdict"] == "pass" and world.calls.count(("5", "v1/pilot/runs")) == 1


def test_failed_settlement_needs_reconciliation(tmp_path, world):
    world.fault = "settle"
    record = pilot_for(tmp_path).start("owner")
    assert record["verdict"] == "pass" and record["needs_reconciliation"] is True


def test_review_and_export(tmp_path, world):
    pilot = pilot_for(tmp_path)
    run = pilot.start("owner")["run_id"]
    with pytest.raises(PilotError):
        pilot.export(run)   # not accepted yet
    for reviewer in ("pilot-worker", VERIFIER, " "):
        with pytest.raises(PilotError):
            pilot.review(run, reviewer=reviewer, accepted=True)
    assert pilot.review(run, reviewer="owner", accepted=True)["review"]["accepted"] is True
    with pytest.raises(PilotError):
        pilot.review(run, reviewer="owner", accepted=False)   # one decision per run
    record = pilot.export(run)
    assert record["revision"] == HELLO_REVISION and record["publication_eligible"] is False
    assert record.pop("digest") == digest(record)
    with pytest.raises(PilotError):
        pilot.start(" ")


def test_only_the_fixed_plan(tmp_path, world):
    from matrix_os.pilot import _Planner
    with pytest.raises(PilotError):
        _Planner().plan("delete everything")
    assert plan_for("p")["steps"][0]["capability"] == "mcp.hello.read"


def test_trace_has_one_root_and_no_text(tmp_path, world):
    record = pilot_for(tmp_path).start("owner")
    body = brain_monitor.run_body(record, 1, 2)
    spans = body["resourceSpans"][0]["scopeSpans"][0]["spans"]
    roots = [s for s in spans if "parentSpanId" not in s]
    assert len(roots) == 1 and len(spans) == len(record["steps"]) + 1
    assert {s["traceId"] for s in spans} == {roots[0]["traceId"]}
    assert all(s.get("parentSpanId", roots[0]["spanId"]) == roots[0]["spanId"] for s in spans)
    sent = json.dumps(body)
    assert TEXT not in sent and TOKEN not in sent and "owner" not in sent


SPEC = json.dumps({"owner": {"role": "operator", "token": "o" * 40},
                   "claude-code": {"role": "engineer", "token": "e" * 40}})


@pytest.fixture
def gateway(tmp_path, world, monkeypatch):
    for key in [k for k in os.environ if k.startswith("MATRIX_PILOT")]:
        monkeypatch.delenv(key)   # a developer's running stack must not leak in
    for key, value in env(tmp_path).items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(pilot_module.time, "sleep", lambda _s: None)
    identities = Identities(SPEC)
    server = make_server(identities, Ledger(tmp_path / "brain.sqlite3", identities), port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def call(path, token="o", body=None):
        request = urllib.request.Request(f"http://127.0.0.1:{server.server_address[1]}{path}",
                                         data=None if body is None else json.dumps(body).encode(),
                                         headers={"Authorization": "Bearer " + token * 40,
                                                  "Content-Type": "application/json"})
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=10) as reply:
                return reply.status, json.loads(reply.read())
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read())

    yield call
    server.shutdown()
    server.server_close()


def test_api_runs_only_what_an_operator_approves(gateway, world):
    assert gateway("/api/pilot", "e")[0] == 403
    assert gateway("/api/pilot/runs", "e", {"approve": True})[0] == 403
    assert gateway("/api/pilot/runs", "x", {"approve": True})[0] == 401
    for body in ({"approve": False}, {"approve": "yes"}, {"approve": True, "goal": "deploy"}, {}):
        assert gateway("/api/pilot/runs", body=body)[0] == 400
    assert world.calls == []
    code, run = gateway("/api/pilot/runs", body={"approve": True})
    assert code == 200 and run["verdict"] == "pass" and run["requested_by"] == "owner"
    assert "session" not in run and "policy_ref" not in run
    path = f"/api/pilot/runs/{run['run_id']}/review"
    assert gateway(path, body={"accepted": "true"})[0] == 400
    assert gateway(path, "e", {"accepted": True})[0] == 403
    code, reviewed = gateway(path, body={"accepted": True})
    assert code == 200 and reviewed["review"]["reviewer"] == "owner"
    assert gateway(path, body={"accepted": False})[0] == 409
    assert gateway("/api/pilot/runs/run_missing/review", body={"accepted": True})[0] in (404, 409)
    listed = gateway("/api/pilot")[1]
    assert listed["enabled"] is True and listed["runs"][0]["run_id"] == run["run_id"]
    assert gateway("/api/health")[1]["execution_enabled"] is True


def repair_file(tmp_path, **changes):
    patch = "diff --git a/x.py b/x.py\n"
    record = {"id": "repair_0a1b2c3d", "created_at": "2027-01-01T00:00:00+00:00", "state": "waiting_approval",
              "patch": patch, "patch_ref": "sha256:" + hashlib.sha256(patch.encode()).hexdigest(),
              "work": "/private/work", **changes}
    folder = tmp_path / "pilot" / "repairs"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "repair_0a1b2c3d.json").write_text(json.dumps(record))
    return record


def test_repair_decision_binds_the_exact_patch(gateway, tmp_path):
    record = repair_file(tmp_path)
    path, ref = "/api/pilot/repairs/repair_0a1b2c3d/decision", record["patch_ref"]
    shown = gateway("/api/pilot")[1]["repairs"][0]
    assert shown["patch_ref"] == ref and "work" not in shown
    assert gateway(path, "e", {"accepted": True, "patch_ref": ref})[0] == 403
    assert gateway(path, body={"accepted": True})[0] == 400
    assert gateway(path, body={"accepted": True, "patch_ref": "sha256:other"})[0] == 409
    assert gateway("/api/pilot/repairs/repair_ffffffff/decision", body={"accepted": True, "patch_ref": ref})[0] == 404
    repair_file(tmp_path, patch="diff --git a/evil.py b/evil.py\n")   # swapped after verification
    assert gateway(path, body={"accepted": True, "patch_ref": ref})[0] == 409
    repair_file(tmp_path)
    code, decided = gateway(path, body={"accepted": True, "patch_ref": ref})
    assert code == 200 and decided["state"] == "approved" and decided["decision"]["reviewer"] == "owner"
    assert gateway(path, body={"accepted": False, "patch_ref": ref})[0] == 409   # one decision


CHAIN = ("MATRIX_HELLO_ROOT", "PILOT_PYTHON", "REPAIR_PYTHON", "REPAIR_PYTHONPATH")


@pytest.mark.skipif(not all(map(os.environ.get, CHAIN)), reason="sibling checkouts are not configured")
def test_seeded_repair_stops_for_a_person_then_closes(tmp_path):
    folder = tmp_path / "pilot"
    values = {**os.environ, "MATRIX_PILOT_DIR": str(folder), "PYTHONPATH": os.environ["REPAIR_PYTHONPATH"]}
    script = [os.environ["REPAIR_PYTHON"], str(Path(__file__).parents[1] / "scripts" / "repair_demo.py")]

    def run(*args):
        return subprocess.run([*script, *args], env=values, capture_output=True, text=True, timeout=120)

    assert run("propose", "--consent-by", "tester", "--coder", "fixture").returncode == 0
    assert "no approved repair" in run("finish").stdout
    pilot = pilot_for(tmp_path)
    record = pilot.repairs()[0]
    assert record["state"] == "waiting_approval" and record["coder"] == "fixture"
    pilot.decide_repair(record["id"], reviewer="tester", accepted=True, patch_ref=record["patch_ref"])
    assert run("finish").returncode == 0
    done = pilot.repairs()[0]
    assert done["state"] == "repaired" and done["matches_original"] is True
    assert done["steps"][-1]["outcome"] == "closed"


def test_api_is_absent_when_off(gateway, monkeypatch, world):
    monkeypatch.delenv("MATRIX_PILOT")
    assert gateway("/api/pilot")[1] == {"enabled": False}
    assert gateway("/api/pilot/runs", body={"approve": True})[0] == 404
    assert gateway("/api/health")[1]["execution_enabled"] is False
    assert world.calls == []
