# Autonomous maintenance

[Architecture](MASTER-ARCHITECTURE.md) · Proposed v1.0

## Enrollment

Keep indexed, eligible, recently tested and actively maintained as separate facts. Require owner consent, license review, a pinned version, supported transport, reproducible fixture, named maintainer, stop control and resource limit. Use an opt-in watchlist outside the generated catalog. Select at most five eligible servers by observed demand, coverage gaps and operating cost. Publish no ranking from placeholder numbers.

| Candidate | Gated experiment |
|---|---|
| [LM-046](pending/LM-046.md) | Calibration only. Match the exact stdio greeting and a seeded failure. |
| [LM-047](pending/LM-047.md) | Independently inspect a controlled HTTP endpoint. |
| [LM-048](pending/LM-048.md) | Read a synthetic PostgreSQL row with a restricted role. |
| [LM-049](pending/LM-049.md) | Search a fake mailbox, zero sends. |
| [LM-050](pending/LM-050.md) | List channels in a mock tenant with revoked-access cases. |
| [LM-051](pending/LM-051.md) | Retrieve a supported passage from a synthetic corpus and abstain otherwise. |

## Incident policy

| Observation | Automated response after opt-in | Stop or escalation |
|---|---|---|
| Release or scheduled check due | Request one isolated run per version and environment. Proposed cadence is daily within quota. | Skip duplicates and paused owners. Skip on budget exhaustion. |
| Transient outage | Retry one safe read after bounded backoff within the original deadline. | Record unavailable, preserve historical proof and withhold a fresh badge. |
| Reproducible regression | Group by version, environment and failing check. Reproduce in a clean fixture. | One incident, one scoped proposal. External owner or missing permission goes to review. |
| Proposed fix | SelfRepair records cause and permitted paths. GitPilot works on one isolated revision. MatrixLab verifies and LangReplay repeats the regression. | Require before-fail and after-pass, unaffected control tests and a reversible patch. |
| Approved release | Retest the exact artifact and refresh public proof only on independent success. | Stale or missing proof stays unverified. Monitor recurrence and restore last known good only with owner authorization. |

Auto-merge, unattended production release and unbounded repair loops are outside the pilot. Pausing an owner or revoking consent must stop queued dispatches too. Test three identical failure reports, two concurrent checks and a late success for an unrelated version. Expect one incident with no accidental closure.
