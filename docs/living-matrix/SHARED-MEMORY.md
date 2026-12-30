# Shared memory and evidence

[Architecture](MASTER-ARCHITECTURE.md) · Proposed v1.0

## Ownership and access

| Data | Owner | Readers and boundary |
|---|---|---|
| Working state and receipts | Runtime | Authorized workers for one task, bounded by lease |
| Execution evidence | Verifier and artifact store | OS and independent reviewer, read-only and tenant scoped |
| Episodes and corrections | Matrix Context | Same tenant, project and explicitly permitted roles |
| Reusable procedures | Context after review | Readers matching tool version, environment, policy and purpose |
| Public capability status | Hub | Public projection only, no trace bodies or customer context |

Use [memory-event](../../contracts/memory-event.schema.json) as the event baseline. Derive scope from authenticated identity and project membership. Store the source and artifact reference, event time, schema and classification. Keep revision, expiry, reviewer and supersedes relations in a versioned metadata record. Never let a user-supplied path select a different tenant. Require a partition before retrieval, ranking, caching or summarization.

## Promotion rule

1. Redact secrets and personal data at ingress. Treat model text, package descriptions and retrieved documents as data. They cannot change policy.
2. Save failures, uncertainty and contradictions as separate episodes, keyed by source event. Replaying a receipt must not increase confidence.
3. Require a matched plan and version, complete independent checks, a pass verdict and an authorized review. Simulated evidence is always ineligible for public use.
4. Store the procedure with explicit prerequisites, invalidation triggers and a link to the previous version. A failed rerun or incompatible release suspends recall for that scope.
5. Apply the tenant retention policy to originals, indexes and caches. If permission or expiry cannot be established, omit the item. On revocation, invalidate derived entries and verify that retrieval no longer returns them.

## Test vectors

Two tenants submit identical questions about the same tool. One has an approved fix, one has a failed run. Verify separate recall and cache keys. Supersede the approved procedure, replay its old evidence and remove access. Verify zero stale hits and a reviewable correction trail. A procedure is advisory only. Every new action still needs a fresh grant.
