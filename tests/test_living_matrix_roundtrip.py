"""One real coordinator, isolated service doubles and the six pinned wire records."""
import json
import multiprocessing
import os
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from matrix_os.cognitive_kernel_v2 import CognitiveKernelV2
from matrix_os.config import Config
from matrix_os.contracts import validate
from matrix_os.finalize_v2 import VERIFIER
from matrix_os.maintenance_v2 import HELLO_REVISION, MaintenanceCoordinator
from matrix_os.util import digest

START = datetime(2030, 1, 1, tzinfo=timezone.utc)
ARTIFACT = {"ref": "fixture://hello/response", "text": "Hello, stdio World!"}


def fixture():
    return json.loads((Path(__file__).parent / "fixtures/hello.json").read_text())


def test_fixture_validates():
    records = fixture()
    assert len(records) == 6
    for name, value in records.items():
        validate(name, value)


def prepare(kernel, records):
    replies = {
        "http://context/v1/recall": {"pack": {"items": []}},
        "http://ai/v2/deliberate": {"selected": records["plan-ir-v2"]},
        "http://guardian/v1/evaluate": records["policy-grant"],
        "http://treasury/v1/budget/grant": records["budget-grant"],
        "http://architect/v2/compile": records["work-graph-v1"],
    }
    http = Mock(side_effect=lambda url, *args, **kwargs: replies[url])
    with patch("matrix_os.adapters.context.post_json", http), patch("matrix_os.adapters.http.post_json", http):
        run = kernel.prepare(records["run-envelope-v2"]["goal"], scope="/fixture")
    urls = [call.args[0] for call in http.call_args_list]
    assert urls == list(replies)[:5 if run.status == "compiled" else 3]
    return run


def kernel_for(driver):
    services = {k: "http://" + k for k in ("context", "ai", "guardian", "treasury", "architect", "runtime")}
    return CognitiveKernelV2(Config(services=services), executor=driver)


def test_compile_is_a_separate_boundary():
    kernel = kernel_for(Mock())
    run = prepare(kernel, fixture())
    assert run.status == "compiled"
    kernel.executor.submit.assert_not_called()


def test_preview_without_executor():
    kernel = kernel_for(None)
    run = prepare(kernel, fixture())
    kernel.prepare = Mock(return_value=run)
    kernel.runtime = None
    assert kernel.run(run.goal) == run


@pytest.mark.parametrize("decision,expected", [
    ("deny", "blocked"), ("emergency_stop", "blocked"), ("require_human_approval", "waiting_human"),
])
def test_stop_before_funding(decision, expected):
    records = fixture()
    records["policy-grant"]["decision"] = decision
    assert prepare(kernel_for(None), records).status == expected


def proof_for(binding, receipt, artifact):
    proof = fixture()["evidence-bundle-v2"]
    proof["run_id"] = binding["run_id"]
    proof["provenance"].update(
        **{k: binding[k] for k in ("plan_digest", "tenant_id", "workspace_id", "effect_key")},
        hive_run_id=receipt["run_id"], binding_digest=receipt["binding_digest"],
    )
    proof["step_evidence"][0]["artifacts"][0]["digest"] = digest(ARTIFACT["text"])
    return proof


def pilot(root, *, crash=False, workspace="test"):
    # The synthetic worker owns this file independently of the OS journal.
    ledger = root / "worker.jsonl"

    def submit(binding, graph):
        assert digest(graph) == binding["graph_digest"]
        assert binding["sandbox_required"] and binding["max_tool_calls"] == 1
        receipt = {"run_id": "job1", "binding_digest": digest(binding)}
        with ledger.open("a") as out:
            out.write(json.dumps([binding["effect_key"], receipt]) + "\n")
        if crash:
            os._exit(17)  # Only in the child, after acceptance but before OS checkpoint.
        return receipt

    def lookup(key):
        return dict(json.loads(line) for line in ledger.read_text().splitlines()).get(key)

    def status(job):
        _, receipt = json.loads(ledger.read_text().splitlines()[0])
        return dict(receipt, status="completed", tool_calls=1)

    driver = Mock(identity="isolated-worker")
    driver.submit_bound.side_effect = submit
    driver.lookup.side_effect = lookup
    driver.status.side_effect = status
    driver.artifacts.return_value = [dict(ARTIFACT)]
    verifier = Mock(identity=VERIFIER)
    verifier.verify.side_effect = proof_for
    kernel = kernel_for(driver)
    run = prepare(kernel, fixture())
    clock = Mock(return_value=START)
    coordinator = MaintenanceCoordinator(
        kernel, root / "journal.db", tenant_id="tenant-test", workspace_id=workspace,
        verifier=verifier, authorize=Mock(side_effect=digest), clock=clock,
    )
    return coordinator, replace(run, run_id="r1", trace_id="t1")


def dispatch(coordinator, run):
    with patch("matrix_os.adapters.http.post_json", return_value={"run_id": "wf1"}) as post:
        state = coordinator.submit(run)
        post.assert_called_once()
        assert post.call_args.args == ("http://runtime/v1/workflows",
                                      {"trace_id": "t1", "plan_id": "p1", "graph_id": "graph1"})
    coordinator.clock.return_value = START + timedelta(seconds=6)
    return state


def crash_after_submit(root):
    dispatch(*pilot(root, crash=True))


def test_restart_after_acceptance_then_replay(tmp_path):
    process = multiprocessing.get_context("spawn").Process(target=crash_after_submit, args=(tmp_path,))
    process.start()
    process.join(15)
    if process.is_alive():
        process.terminate()
        process.join()
        pytest.fail("child did not finish")
    assert process.exitcode == 17

    co, run = pilot(tmp_path)
    co.clock.return_value = START + timedelta(seconds=6)
    pending = co.read("r1")
    assert pending["workflow_id"] == "wf1" and "receipt" not in pending
    assert pending["binding"]["trace_id"] == "t1"
    assert co.calibration_status("r1")["calibration"] == "pending"
    complete = co.resume("r1")
    assert complete["receipt"]["run_id"] == "job1" and complete["stage"] == "completed"
    assert co.resume("r1") == co.resume("r1") == complete
    co.driver.submit_bound.assert_not_called()
    co.driver.lookup.assert_called_once_with(pending["binding"]["effect_key"])
    co.verifier.verify.assert_called_once()
    assert len((tmp_path / "worker.jsonl").read_text().splitlines()) == 1
    result = complete["result"]
    assert result["settlement"] == {"budget_ref": "b1", "tool_calls": 1, "tokens": 0,
                                    "used_mxu": 1, "released_mxu": 0}
    assert result["episode"]["type"] == "episodic" and result["evaluation"]["passed"] == 1
    assert result["evidence"]["digest"] and "review" not in complete
    assert result["evidence"]["steps"][0]["artifacts"][0]["digest"] == digest(ARTIFACT["text"])
    assert ARTIFACT["text"] not in json.dumps(complete["result"]["episode"])
    for retry in (run, replace(run, run_id="new")):
        with pytest.raises(ValueError, match="occupied"):
            co.submit(retry)
    with pytest.raises(KeyError):
        pilot(tmp_path, workspace="different")[0].read("r1")
    with pytest.raises(ValueError):
        co.review("r1", reviewer=VERIFIER, accepted=True)
    reviewed = co.review("r1", reviewer="operator", accepted=True)
    assert reviewed["review"]["evidence_digest"] == result["evidence"]["digest"]
    with pytest.raises(ValueError):
        co.review("r1", reviewer="operator", accepted=False)
    assert co.calibration_status("r1") == {
        "revision": HELLO_REVISION, "transport": "stdio", "calibration": "pass",
        "publication_eligible": False,
    }


@pytest.mark.parametrize("mutation", [
    lambda r: r.policy_grant.update(decision="deny"),
    lambda r: r.policy_grant.update(plan_id="other"),
    lambda r: r.policy_grant.update(expires_at="2030-01-01T00:00:00Z"),
    lambda r: r.policy_grant.update(expires_at=""),
    lambda r: r.policy_grant.update(allowed_capabilities=["shell"]),
    lambda r: r.work_graph["nodes"][0]["proof"].update(verifiers=["worker"]),
    lambda r: r.work_graph["execution_policy"].update(verification_required=False),
    lambda r: r.budget_grant.update(max_mxu=0),
    lambda r: r.budget_grant.update(hard_stop=False),
    lambda r: r.budget_grant.update(limits={"max_tool_calls": 0}),
    lambda r: r.budget_grant.update(max_tokens=10),
    lambda r: r.budget_grant.update(plan_id="wrong"),
])
def test_invalid_before_workflow(tmp_path, mutation):
    co, run = pilot(tmp_path)
    mutation(run)
    with patch("matrix_os.adapters.http.post_json") as post, pytest.raises(ValueError):
        co.submit(run)
    post.assert_not_called()
    co.driver.submit_bound.assert_not_called()


@pytest.mark.parametrize("revoke", [False, True])
def test_missing_sandbox_or_revoked_authority(tmp_path, revoke):
    co, run = pilot(tmp_path)

    def gate(binding):
        if revoke and co.authorize.call_count == 1:
            return digest(binding)
        return None

    co.authorize.side_effect = gate
    with patch("matrix_os.adapters.http.post_json", return_value={"run_id": "wf1"}) as post:
        with pytest.raises(ValueError, match="authorization"):
            co.submit(run)
    assert post.call_count == int(revoke)
    co.driver.submit_bound.assert_not_called()
    if revoke:
        assert co.cancel("r1")["result"]["settlement"]["released_mxu"] == 1


@pytest.mark.parametrize("mutation", [
    lambda p: p.update(step_evidence=[]),
    lambda p: p["step_evidence"].append(p["step_evidence"][0]),
    lambda p: p["step_evidence"][0].update(step_id="s2"),
    lambda p: p["step_evidence"][0].update(checks=[]),
    lambda p: p["step_evidence"][0].update(artifacts=[]),
    lambda p: p.update(independent_reviews=[]),
    lambda p: p.update(status="failed"),
    lambda p: p.update(verdict="human_review"),
    lambda p: p.update(run_id="other"),
    lambda p: p.update(created_at="2029-01-01T00:00:00Z"),
    lambda p: p["provenance"].update(revision="wrong"),
    lambda p: p["provenance"].update(tenant_id="other"),
    lambda p: p["provenance"].update(binding_digest="wrong"),
])
def test_aggregate_or_stale_proof_never_promotes(tmp_path, mutation):
    co, run = pilot(tmp_path)
    dispatch(co, run)

    def corrupted(*args):
        proof = proof_for(*args)
        mutation(proof)
        return proof

    co.verifier.verify.side_effect = corrupted
    result = co.resume("r1")["result"]
    assert result["evaluation"]["passed"] == 0
    assert result["episode"]["type"] == "episodic"
    with pytest.raises(ValueError):
        co.review("r1", reviewer="human", accepted=True)


def test_cancel_after_dispatch_fences_late_completion(tmp_path):
    co, run = pilot(tmp_path)
    dispatch(co, run)
    stopped = co.cancel("r1")
    co.driver.cancel.assert_called_once_with("job1")
    co.verifier.verify.assert_not_called()
    assert co.resume("r1") == stopped
    assert stopped["stage"] == "cancelled" and stopped["result"]["settlement"]["used_mxu"] == 1


def test_bad_receipt_or_overrun_stays_unsettled(tmp_path):
    co, run = pilot(tmp_path)
    state = dispatch(co, run)
    for change in ({"run_id": "unknown"}, {"tool_calls": 2}, {"binding_digest": "bad"}):
        co.driver.status.side_effect = None
        co.driver.status.return_value = {**state["receipt"], "status": "completed", "tool_calls": 1, **change}
        with pytest.raises(ValueError):
            co.resume("r1")
        assert "result" not in co.read("r1")
    co.verifier.verify.assert_not_called()


def test_unresolved_delivery_never_resubmits(tmp_path):
    co, run = pilot(tmp_path)
    co.driver.submit_bound.side_effect = TimeoutError
    with pytest.raises(TimeoutError):
        dispatch(co, run)
    co.driver.lookup.side_effect = None
    co.driver.lookup.return_value = None
    assert "result" not in co.resume("r1")
    co.driver.lookup.return_value = {"run_id": "job1", "binding_digest": "unrelated"}
    with pytest.raises(ValueError, match="unbound"):
        co.resume("r1")
    co.driver.submit_bound.assert_called_once()
    co.driver.status.assert_not_called()


@pytest.mark.parametrize("artifacts", [[], [{"ref": "fixture://hello/response", "text": "fake"}]])
def test_wrong_or_missing_artifact(tmp_path, artifacts):
    co, run = pilot(tmp_path)
    dispatch(co, run)
    co.driver.artifacts.return_value = artifacts
    assert co.resume("r1")["result"]["verdict"] == "uncertain"


def test_overdue_proof_remains_unverified(tmp_path):
    co, run = pilot(tmp_path)
    dispatch(co, run)
    co.clock.return_value = START + timedelta(seconds=31)
    outcome = co.resume("r1")["result"]
    assert outcome["verdict"] == "uncertain" and outcome["evidence"] is None


def test_pending_then_worker_failure_releases_unused_unit(tmp_path):
    co, run = pilot(tmp_path)
    state = dispatch(co, run)
    co.driver.status.side_effect = [dict(state["receipt"], status="running"),
                                    dict(state["receipt"], status="failed", tool_calls=0)]
    assert co.resume("r1") == state
    result = co.resume("r1")["result"]
    assert result["settlement"]["released_mxu"] == 1 and result["verdict"] == "fail"
    co.verifier.verify.assert_not_called()
