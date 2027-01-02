"""Live Agent-Matrix v2 cognitive orchestration path.

The v0 Kernel remains stable. This module is the additive contract-first path
for the distributed stack.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Dict, List, Optional

from .adapters import (
    HttpArchitect,
    HttpGuardian,
    HttpHiveDriver,
    HttpMatrixAI,
    HttpRuntime,
    HttpTreasury,
    MatrixContextMemory,
)
from .config import Config
from .contracts import validate
from .util import new_id


@dataclass
class CognitiveRunV2:
    run_id: str
    trace_id: str
    goal: str
    status: str
    plan: Dict = field(default_factory=dict)
    policy_grant: Dict = field(default_factory=dict)
    budget_grant: Dict = field(default_factory=dict)
    work_graph: Dict = field(default_factory=dict)
    runtime_run: Dict = field(default_factory=dict)
    execution: Dict = field(default_factory=dict)
    reasons: List[str] = field(default_factory=list)


class CognitiveKernelV2:
    """Matrix OS is the only component coordinating the global v2 sequence."""

    def __init__(
        self,
        config: Optional[Config] = None,
        *,
        ai=None,
        guardian=None,
        treasury=None,
        context=None,
        architect=None,
        runtime=None,
        executor=None,
    ) -> None:
        self.config = config or Config.load()
        self.ai = ai or HttpMatrixAI.from_config(self.config)
        self.guardian = guardian or HttpGuardian.from_config(self.config)
        self.treasury = treasury or HttpTreasury.from_config(self.config)
        self.context = context or MatrixContextMemory.from_config(self.config)
        self.architect = architect or HttpArchitect.from_config(self.config)
        self.runtime = runtime or (
            HttpRuntime.from_config(self.config) if self.config.services.get("runtime") else None
        )
        self.executor = executor or (
            HttpHiveDriver.from_config(self.config) if self.config.services.get("hive") else None
        )

    def prepare(
        self,
        goal: str,
        *,
        scope: str = "/",
        capabilities: List[str] | None = None,
        human_approved: bool = False,
    ) -> CognitiveRunV2:
        """Obtain a plan and grants without creating or submitting a workflow."""
        run_id = new_id("run")
        trace_id = new_id("trace")

        # Remember -> Deliberate.
        context = self.context.retrieve(goal, scope=scope, limit=8)
        plan = self.ai.plan(goal, context=context, capabilities=capabilities or [])

        validate("plan-ir-v2", plan)

        # Govern.
        grant = self.guardian.evaluate(plan)
        validate("policy-grant", grant)
        if grant["plan_id"] != plan["plan_id"]:
            raise ValueError("policy belongs to a different plan")
        decision = grant["decision"]
        reasons = self.guardian.reasons(grant)

        if decision in {"deny", "emergency_stop"}:
            return CognitiveRunV2(
                run_id, trace_id, goal, "blocked",
                plan=plan, policy_grant=grant, reasons=reasons,
            )
        if decision == "require_human_approval" and not human_approved:
            return CognitiveRunV2(
                run_id, trace_id, goal, "waiting_human",
                plan=plan, policy_grant=grant, reasons=reasons,
            )

        # Fund -> Compile.
        budget = self.treasury.grant(plan)
        validate("budget-grant", budget)
        if budget["plan_id"] != plan["plan_id"]:
            raise ValueError("budget belongs to a different plan")
        graph = self.architect.compile(plan)
        validate("work-graph-v1", graph)
        if graph["plan_id"] != plan["plan_id"]:
            raise ValueError("graph belongs to a different plan")
        return CognitiveRunV2(
            run_id, trace_id, goal, "compiled", plan=plan, policy_grant=grant,
            budget_grant=budget, work_graph=graph, reasons=reasons,
        )

    def run(
        self,
        goal: str,
        *,
        scope: str = "/",
        capabilities: List[str] | None = None,
        human_approved: bool = False,
        workspace: Dict | None = None,
        tenant: Dict | None = None,
    ) -> CognitiveRunV2:
        run = self.prepare(
            goal, scope=scope, capabilities=capabilities, human_approved=human_approved,
        )
        if run.status != "compiled":
            return run

        if self.runtime is not None:
            run.runtime_run = self.runtime.create_workflow(
                trace_id=run.trace_id,
                plan_id=run.plan["plan_id"],
                graph_id=run.work_graph["graph_id"],
            )

        if self.executor is None:
            return run

        execution = self.executor.submit(
            work_graph=run.work_graph,
            policy_grant=run.policy_grant,
            budget_grant=run.budget_grant,
            trace={"matrix_run_id": run.run_id, "trace_id": run.trace_id},
            workspace=workspace or {},
            tenant=tenant or {},
        )

        if self.runtime is not None and run.runtime_run.get("run_id"):
            self.runtime.transition(
                run.runtime_run["run_id"],
                "running",
                event_type="hive_submitted",
                payload={"hive_run_id": execution.get("run_id")},
            )
        return replace(run, status="executing", execution=execution)
