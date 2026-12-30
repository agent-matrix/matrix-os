# Communication contracts

[Architecture](MASTER-ARCHITECTURE.md) · Proposed interoperability profile v1.0

## Use the adapters as the wire reference

[HttpService and its clients](../../matrix_os/adapters/http.py) send the shapes below. The conceptual service names in protocol_v2.py do not guarantee each body or server route. Pin each provider revision and exercise a mock and the intended server in isolation before enabling it.

| Caller → receiver | Request | Result and compatibility check |
|---|---|---|
| OS → Matrix AI | POST `/v2/deliberate` with goal, context, capabilities | Extract `selected` then validate PlanIR v2. Never authorize the other candidates. |
| OS → Guardian | POST `/v1/evaluate` with `{plan}` | Validate policy-grant and bind to the same plan bytes. The evaluator on another host can share this path, so select by service identity. |
| OS → Treasury | POST `/v1/budget/grant` with `{plan}` | Validate budget-grant including hard stop. Keep the tool-call limit in the negotiated extension. |
| OS → Architect | POST `/v2/compile` with `{plan}` | WorkGraph v1 must preserve each step, dependency, proof and scope. No new capability. |
| OS → Runtime | POST `/v1/workflows` with trace_id, plan_id, graph_id, then POST `/v1/workflows/{id}/transition` with target, checkpoint, event_type, payload | LM-008 tracks the proposed provider in Runtime PR 4. Require the handler on the selected revision. Store workflow ID separately. |
| OS → Hive driver | POST `/v2/runs` with work_graph, policy_grant, budget_grant, trace, workspace, tenant | Save driver ID. Read `/runs/{id}` and `/runs/{id}/artifacts` using this ID. Validate the artifact list separately. |
| OS → Context | POST `/v1/recall` and `/v1/remember` | [Context adapter](../../matrix_os/adapters/context.py) reads pack.items or items. Require explicit partition on both paths. |
| OS → verification worker | Proposed artifact handoff by immutable reference | MatrixLab GET `/verify` serves HTML. Use an isolated harness with an evidence adapter. Never accept a page load as a test verdict. |

The current Hive projection omits decision and plan binding, supplies an empty forbidden list and does not transmit the runtime ceiling. Check those constraints **before** dispatch and enforce them at the receiver using an authenticated, versioned binding. If either side cannot enforce a limit, stop. Do not silently relax the existing strict schemas.

## One task, three transports

- **A2A** delegates bounded work. MatrixLink wraps structured data in a data part for its current `/message/send` client. Negotiate version and streaming capability before using that profile. Do not assume portability to every external A2A agent.
- **MCP** invokes one approved tool. Pin server identity, transport and tool schema. Initialize, list, compare, then call. Treat every response as untrusted data.
- **Events** report facts. Use a transactional outbox with the workflow update and a consumer inbox keyed by tenant and event ID. A delivery acknowledgement does not authorize another step.

### Proposed A2A data part

```json
{
  "type": "matrix.task.v1",
  "run_id": "r1", "trace_id": "t1", "task_id": "s1",
  "parent_task_id": null, "attempt_id": "a1", "tenant_id": "tenant-test",
  "plan_id": "p1", "plan_digest": "synthetic-plan-1", "graph_id": "graph1",
  "capability": "mcp.hello.read", "target_ref": "fixture://hello/stdio",
  "policy_ref": "g1", "budget_ref": "b1", "proof_ref": "fixture://graph1/s1",
  "deadline": "2030-01-01T00:00:30Z", "effect_key": "tenant-test/r1/s1/1"
}
```

The example is synthetic. Resolve references within the authenticated tenant. The receiver checks the caller, permission, deadline, remaining quota and target binding. Persist **accepted** before work. Return task ID, attempt ID, state, usage and artifact references. Reject unknown major versions before starting work. A conflicting payload under the same effect key is a conflict. An identical retry returns the saved receipt.

### Event semantics

Require event_id, tenant_id, run_id, task_id, attempt_id, sequence, type, occurred_at and payload_ref. Keep the same effect key across retries and issue a new attempt ID. Partition by tenant and run. Apply the next sequence only. On gaps, request replay and stop dependent tasks. Quarantine malformed or repeatedly failed events for operator review. Redelivery is normal. If an external effect has an unknown outcome, reconcile it before any retry.

| Fact | Producer | Consumer action |
|---|---|---|
| task.accepted | Worker | Map the remote receipt to the OS task |
| task.completed | Worker | Schedule verification once |
| proof.recorded | Independent verifier | OS checks coverage and binding |
| run.cancelled | OS | Stop workers and reconcile reservations |
| release.checked | Maintainer | Propose an evidence refresh for that exact version |

## Fixture boundary

[hello.json](fixtures/hello.json) groups six **separate** schema instances under their schema names. It is not a request body. Use the fixed clock at 2030-01-01T00:00:00Z, a fake tenant, simulated grants and an offline verifier. Never issue real credentials, promote this proof or send these objects to production. See [execution checks](EXECUTION-PLAN.md).
