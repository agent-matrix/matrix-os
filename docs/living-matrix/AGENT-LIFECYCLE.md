# Agent lifecycle

[Architecture](MASTER-ARCHITECTURE.md) · Proposed v1.0

## Membership and delegation

1. Register a versioned [agent card](../../contracts/agent-card.schema.json) and independently verify provider identity, capability, allowed transport and isolation. A card describes a capability. Guardian decides whether it may be used.
2. Select the least privileged eligible agent. Freeze goal, success criteria, tenant, capability, approved target and cost envelope. Abstain on ambiguous identity.
3. Create one coordinator, one worker and a distinct verifier for the pilot. Limit fan-out to one worker, delegation depth to one and external writes to zero. A delegation request returns to OS for a new decision. Reject ancestor cycles and transfers larger than the unreserved balance.
4. Lease a task to one worker. Store its receipt and renewal deadline. Expired leases stop new effects. Reconcile downstream state before retrying. Keep the logical task stable across attempts.
5. Collect artifact references and reconcile usage on every exit. Revoke leases, dispose of temporary data and confirm teardown. An uncertain result requires review before continuing.

## Run state versus worker state

Use [ALLOWED_TRANSITIONS](../../matrix_os/protocol_v2.py) for the OS run, with compare-and-set on the persisted sequence. Keep worker status, verifier verdict and publication decision in separate fields. Never insert an unknown status into the run enum.

| Boundary | Required decision |
|---|---|
| created → observing → remembering → discovering → deliberating | Resolve identity, scoped context and eligible versions. No side effects. |
| deliberating → governing | Freeze the candidate and check that each criterion has a verifier. |
| governing → waiting_human or funding | Persist the approval request. Recheck the exact plan before resuming. Denial terminates through a legal failure path. |
| funding → simulating → compiling | Reserve finite resources. A changed proposal returns through deliberation and requires fresh grants. |
| compiling → executing | Validate proof coverage, graph topology and grant binding. Persist the dispatch intent before submission. |
| executing → verifying → evaluating | A worker completion is a candidate. Check artifact integrity and independent results before scoring. |
| evaluating → learning → completed | Record outcomes. A learning step can record “no promotion”. Approved procedures have an additional review gate. |

The current v2 return values `blocked` and `compiled` describe local outcomes. Runtime `running` describes a downstream workflow. Map these explicitly. On stop, immediately fence new work, request cancellation, save actual usage, and select only an allowed terminal transition. In stages without a direct cancellation edge, record the stop and choose the legal failure path. Do not equate rollback requested with rollback proven.

## Recovery rehearsal

Kill the coordinator after receipt and before checkpoint. A restarted coordinator must load the same tenant, run, task, remote ID and effect key. Replay the receipt twice and deliver a delayed completion after cancellation. Expect one execution, one settlement and zero reactivation of terminal work. Escalate an unresolvable remote outcome.
