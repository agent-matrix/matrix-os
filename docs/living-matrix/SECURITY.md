# Security and isolation review

[Architecture](MASTER-ARCHITECTURE.md) · Proposed v1.0

## Required controls

| Boundary | Preventive control | Negative evidence to retain |
|---|---|---|
| Public chat → service | Same-origin endpoint, bounded input, rate limit, explicit consent for actions | A suggested command is displayed but never executed |
| Agent → agent | Authenticate both ends, enforce tenant and audience, restrict delegated capabilities | A cross-tenant or stale receipt cannot change state |
| Plan → worker | Bind immutable plan bytes, graph, resource scope, expiry, policy version and approval to the grant record | Same ID with different bytes stops before submit |
| Service → provider | Explicit locality and data classification, short-lived service references, network allowlist | Provider outage never causes unapproved external traffic |
| Package → sandbox | Pinned source, disposable filesystem, disabled network by default, hard runtime and resource limits | Missing sandbox produces an unevaluated result and no host fallback |
| Repair → Git | Isolated worktree, path allowlist, separate reviewer, no credentials in prompts | Unrelated changes and unapproved releases stop |
| Evidence → public listing | Validate artifact, provenance, coverage, age, tenant release permission and data minimization | Synthetic or customer evidence cannot produce a public badge |

## Grant handling

The service adapter currently supports an operator token. Before multi-tenant use require scoped service identities. Match a verified caller to the tenant, workspace, actor and approved target server-side. Store a grant binding separately when the legacy body cannot carry one. Reject a missing or expired binding on the governed path. Recompute the digest of the stored immutable plan with an established library. Do not infer identity from task text.

Only an explicit allow or a satisfied constrained decision can proceed. Verify the sandbox before honoring require_sandbox. Require a stored, matching, unexpired human decision for require_human_approval. Enforce the intersection of requested, approved and remaining limits. Unknown decisions, empty permissions, emergency stop or an unenforceable limit block dispatch.

## Incident and rollback

Fence the affected tenant and stop leases first. Reconcile receipts and usage without issuing new effects. Preserve minimal redacted audit evidence and identify the last approved version. A human owner authorizes recovery. Restore service only after an isolated check verifies scope and a second check confirms the old defect is absent. Never weaken a guard to restore availability.
