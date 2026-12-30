# Living Matrix architecture v1.0

**Decision for review** · Matrix OS owns the global run. Start by demonstrating one verifiable, read-only MCP call, then test maintenance and a customer workflow. The architecture version is independent of the wire schemas. No production service or provider change is included.

## What exists on the audited branch

[The local kernel](../../matrix_os/kernel.py) runs a governed loop. [CognitiveKernelV2](../../matrix_os/cognitive_kernel_v2.py) coordinates services up to submission and returns a local result such as `compiled` or `executing`. [The protocol](../../matrix_os/protocol_v2.py) separately defines global stages, including verification and learning. The missing integration is a durable path from a submitted job to an independently supported outcome. Service source and PRs were inspected. Live interoperability is unproven.

## Decision boundaries

```mermaid
flowchart TD
    H["MatrixHub discovery"] -->|Explicit goal| O["Matrix OS"]
    M["Maintainer"] -->|Check request| O
    O <-->|Proposal| A["Matrix AI"]
    O <-->|Decision and limits| G["Guardian and Treasury"]
    O -->|Approved plan| C["Architect"]
    C -->|WorkGraph| O
    O <-->|Record and resume| R["Runtime"]
    O -->|Scoped job| D["Hive driver"]
    D -->|Agent task| L["MatrixLink"]
    D -->|Tool request| T["MCP endpoint"]
    L --> E["Candidate artifacts"]
    T --> E
    E --> V["Independent MatrixLab check"]
    V -->|Evidence| O
    O -->|Reviewed result| K["Context"]
    O -->|Public evidence only| H
```

| Decision | Authority | Result other components can consume |
|---|---|---|
| What to do next | OS after policy, budget and plan checks | One versioned transition intent |
| Which facts survive restart | Runtime storage under OS control | Ordered events, checkpoint and downstream job references |
| Whether to allow a capability | Guardian plus required operator approval | Scoped grant, expiry and reason |
| How much to spend | Treasury | Reservation, remaining limits and reconciliation |
| Whether a result is correct | Independent verifier using criteria frozen before execution | Evidence bundle, never a deployment command |
| Whether to publish or deploy | Human owner | Separate recorded decision tied to the exact revision |

## Three product milestones

1. **Discovery.** Ask for a capability. Offer a specific tested version with age, instructions and an explicit review step. If evidence is absent, show uncertainty. Measure time to a first verified call.
2. **Maintenance.** Reproduce a seeded regression with a pinned, consented server. SelfRepair diagnoses and GitPilot proposes a minimal diff. A second environment must fail before and pass after. Revalidate the approved release before restoring the recommendation.
3. **Enterprise delivery.** A synthetic support team asks for a cited policy answer and a read-only ticket summary. Designer captures tenancy, data boundary, success cases and reviewer. Builder emits the controlled bundle. Agent Generator exports a reproducible agent. GitPilot implements one allowed change. Prove isolation, rollback and ongoing checks before considering a customer deployment.

## Design tradeoffs

Keep the current HTTP adapters for the pilot. Use a durable outbox before adding a broker. Consider NATS JetStream only if a measured backlog, reconnect or fan-out problem warrants another service. Runtime persists workflow facts while OS decides transitions. Reuse existing catalog search, gateway controls and telemetry. A second scheduler, a new public dashboard and a second grant issuer would create conflicting sources of truth.

## Review guide

| Review question | Specification |
|---|---|
| What is the first implementation? | [LM-001](LM-001.md) and [fixture](fixtures/hello.json) |
| What crosses a boundary? | [Communication](COMMUNICATION.md) |
| Who can advance or cancel a run? | [Agent lifecycle](AGENT-LIFECYCLE.md) |
| What may be recalled? | [Shared memory](SHARED-MEMORY.md) |
| When can a repair be proposed? | [Autonomy](AUTONOMY.md) |
| Which permissions are required? | [Security](SECURITY.md) |
| Which model or reviewer handles a task? | [Model routing](MODEL-ROUTING.md) |
| How do we measure value? | [Economics](ECONOMICS.md) |
| Where does each public change belong? | [Repository map](REPOSITORY-MAP.md) |
| Which gates come first? | [Execution plan](EXECUTION-PLAN.md) |
