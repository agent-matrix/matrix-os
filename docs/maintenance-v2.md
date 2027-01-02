# LM-001 · Recover one offline maintenance run

This pilot covers the pinned hello fixture from [the LM-001 plan](https://github.com/agent-matrix/matrix-os/pull/14). It has no production entry point. An opt-in local entry point now connects it to real services on loopback: see [Run the Living Matrix pilot](living-matrix-pilot.md). The public kernel, CLI and dashboard keep their existing entry points. No server, provider or package needs to run for the focused check.

## Reproduce

From the repository root with development dependencies installed, run

```sh
python -m pytest -q tests/test_living_matrix_roundtrip.py tests/test_cognitive_kernel_v2.py tests/test_protocol_v2.py
make validate && make test
```

The test validates six wire records separately and feeds the plan, grants and graph through the existing HTTP adapters with a stubbed transport. The fixture's original evidence has synthetic digests. The test verifier binds its response to the actual dispatch and artifact. The crash test starts a child, records a synthetic worker acceptance on disk and exits before Matrix OS can checkpoint the job ID. A new coordinator recovers that ID by effect key. Two further deliveries must return the same decision.

## Integration boundary

1. Call `kernel.prepare(goal, scope=...)` with a caller-authorized recall scope. Stop on any result other than `compiled`. This path reads context, plans, checks policy, requests a budget and compiles. It does not create a workflow. Existing `kernel.run()` callers keep their legacy behavior, including the preview without an executor.
2. Construct `MaintenanceCoordinator` with that kernel, an operator-private persistent SQLite path, authenticated tenant and workspace, an independent verifier, and an authorization resolver. Use one journal for the lifetime of those reservations. Only trusted application code may supply these ports, clock and reviewer identity.
3. Call `submit(prepared)` once. Save the OS run ID and poll `resume(run_id)` across restarts. A workflow ID, job ID or successful transport response alone proves nothing about success. Use `cancel(run_id)` to fence progress and request worker cancellation. While status is ambiguous, keep reconciling.
4. Read the internal result for the evaluation, checked evidence, local usage and redacted episode. Record a separate human decision with `review(run_id, reviewer=..., accepted=...)`. Only `calibration_status` is intended for projection. Even a reviewed pass cannot mark a release tested or maintained.

| Port | Required behavior before any live adoption |
| --- | --- |
| Authorization | Resolve original grant references in the authenticated scope. Check current policy, digests, pinned target, isolated runtime, remaining quota and deadline. Return the exact binding digest only on success. A hash alone cannot authenticate a caller. The test echo is deliberately synthetic. |
| Runtime | Map the trace, plan and graph to a durable workflow. Reconcile ambiguous workflow creation out of band. This pilot records progression in SQLite and does not advance remote Runtime stages. |
| Worker | Authenticate both sides. Enforce the version, graph and grant bindings again at execution. Pin the hello revision, stdio schema, empty arguments, one call, one MXU, zero model tokens and at most 30 seconds. Persist acceptance by effect key before the call. Require identical payload on replay. Support lookup, idempotent cancellation, terminal usage and artifacts. Never execute free text from the graph. |
| Verifier | Run independently from the worker. Check only an inert fixture artifact. Return a fresh EvidenceBundle v2 scoped to this job and binding, with exactly one matching check and artifact digest. The public HTML verification page is unsuitable. |
| Accounting and memory | Local settlement and episodic records are committed together with the decision. External delivery, authenticated reviewer routing and procedural promotion remain separate work. Any future delivery must deduplicate on the stable effect key. |

The pilot rejects the existing unbound Hive adapter. Provision real authenticated ports and run the cross-service test in isolation before enabling any external work. Never accept arbitrary adapter objects or an authority callback from a request.

## Recovery and rollback

Stop new submissions first. Protect the journal like private operational data. A reservation in `compiling` may have a workflow but cannot have a worker submission. Check Runtime by trace before cancelling it. A reservation in `executing` without a job ID may already have reached the worker. Reconcile by effect key and keep it open when lookup is inconclusive. An invalid receipt or impossible usage also needs operator reconciliation. Missing or stale proof cannot create a pass. Retain completed rows read-only and disconnect the pilot after reconciliation. Never retry by silently changing the run, budget or execution path.
