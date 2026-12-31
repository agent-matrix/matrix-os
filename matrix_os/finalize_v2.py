"""Contract checks for the single, isolated hello maintenance profile.

The verifier is an independent, trusted port. Neither a worker-supplied verdict
nor the structural validity of an EvidenceBundle is sufficient.
"""
from __future__ import annotations

from datetime import datetime, timezone
from math import isfinite

from .cognitive_kernel_v2 import CognitiveRunV2
from .contracts import validate
from .util import digest

CAPABILITY = "mcp.hello.read"
CRITERION = "Exact text Hello, stdio World!"
VERIFIER = "isolated-stdio-oracle"


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


def instant(value: str) -> datetime:
    timestamp = datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
    require(timestamp.tzinfo is not None, "timezone required")
    return timestamp.astimezone(timezone.utc)


def check_candidate(run: CognitiveRunV2) -> None:
    """Reject any task outside this profile before creating a workflow."""
    require(run.status == "compiled" and not run.execution and not run.runtime_run,
            "expected an undispatched plan")
    plan = validate("plan-ir-v2", run.plan)
    policy = validate("policy-grant", run.policy_grant)
    budget = validate("budget-grant", run.budget_grant)
    graph = validate("work-graph-v1", run.work_graph)
    require(all(g["plan_id"] == plan["plan_id"] for g in (policy, budget, graph)),
            "inconsistent plan reference")
    require(all(isinstance(key, str) and key.strip() for key in
                (run.run_id, run.trace_id, policy["grant_id"], budget["grant_id"])),
            "missing identity")
    require(policy["decision"] in {"allow", "allow_with_limits", "require_sandbox"}
            and policy.get("allowed_capabilities") == [CAPABILITY]
            and not policy.get("forbidden_capabilities"), "outside the approved scope")
    require(bool(policy.get("expires_at")), "missing grant expiry")
    limits = budget.get("limits")
    require(budget["hard_stop"] and isfinite(budget["max_mxu"]) and budget["max_mxu"] >= 1
            and budget.get("max_tokens") == 0 and budget.get("max_runtime_seconds", 0) > 0
            and isinstance(limits, dict) and type(limits.get("max_tool_calls")) is int
            and limits["max_tool_calls"] >= 1, "invalid or exhausted budget")
    require(plan["goal"] == graph["goal"] == run.goal, "goal changed")
    require(len(plan["steps"]) == len(graph["nodes"]) == 1, "expected one step")
    step, node = plan["steps"][0], graph["nodes"][0]
    require(step["capability"] == CAPABILITY and step["risk"] == "low"
            and step["objective"] == "Invoke hello with {}" and not step.get("inputs")
            and not step.get("rollback") and not step.get("preconditions")
            and not step.get("allowed_paths") and not step.get("depends_on")
            and step["success_criteria"] == [CRITERION] and step["verifiers"] == [VERIFIER],
            "unsupported step or proof")
    require(step["step_id"].strip() and step["step_id"] == node["node_id"]
            and all(step[k] == node[k] for k in ("objective", "capability", "risk"))
            and all(step.get(k, []) == node.get(k, []) for k in
                    ("inputs", "depends_on", "preconditions", "expected_outputs"))
            and step.get("rollback") == node.get("rollback")
            and all(node["proof"][k] == step[k] for k in ("success_criteria", "verifiers")),
            "compiled node differs from approved step")


def assess(binding: dict, receipt: dict, artifact: dict, evidence: dict, now: datetime) -> str:
    """Return a positive verdict only for a complete match to the frozen request."""
    validate("evidence-bundle-v2", evidence)
    require(evidence["run_id"] == binding["run_id"] and evidence["plan_id"] == binding["plan_id"],
            "unrelated evidence")
    require(instant(binding["issued_at"]) <= instant(evidence["created_at"]) <= now
            and now < instant(binding["deadline"]), "stale or future proof")
    provenance = evidence.get("provenance", {})
    require(provenance.get("binding_digest") == receipt["binding_digest"], "wrong binding")
    require(all(provenance.get(k) == binding[k] for k in
                ("plan_digest", "revision", "tenant_id", "workspace_id", "effect_key"))
            and provenance.get("hive_run_id") == receipt["run_id"], "wrong provenance")
    if evidence["status"] != "passed" or evidence["verdict"] != "pass":
        return "fail" if (evidence["status"], evidence["verdict"]) == ("failed", "fail") else "uncertain"

    steps = evidence["step_evidence"]
    require(len(steps) == 1 and steps[0]["step_id"] == binding["step_id"], "incomplete coverage")
    step = steps[0]
    require(step["checks"] == [{"criterion": CRITERION, "verifier": VERIFIER, "result": "pass"}],
            "incorrect or incomplete checks")
    require(evidence.get("independent_reviews") == [{"reviewer": VERIFIER, "verdict": "pass"}],
            "missing independent review")
    require(artifact.get("ref") == "fixture://hello/response"
            and artifact.get("text") == "Hello, stdio World!"
            and step.get("artifacts") == [{"ref": artifact["ref"], "digest": digest(artifact["text"])}],
            "artifact mismatch")
    return "pass"
