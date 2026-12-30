# Model routing and engineering handoff

[Architecture](MASTER-ARCHITECTURE.md) · Proposed v1.0

## Engineering work

| Work | Suggested reasoning when available | Review required |
|---|---|---|
| Inventory, links, small documentation changes | Medium | Check source and diff |
| Scoped implementation and tests | High | Repeat acceptance case on a clean checkout |
| Cross-service architecture, recovery, isolation, conflicting evidence | Extra High or Max when available | Independent design and failure review |

These are workload preferences. A Markdown file cannot switch the current chat, provision a provider, invoke another assistant or determine its billing. Use supported settings in the selected client. In ChatGPT, work can continue directly through GitHub. Claude Code is an optional independent reviewer with separate access.

One writer per branch. Read local guidance and linked live work. Pin base and head. Keep architecture decisions in the numbered plan. Use a separate implementation PR. Provide a redacted failing fixture, commands, results, skipped checks, contract changes, budget and rollback. The reviewer repeats positive and negative cases independently, cites exact file and line for each defect, and reports blocked, changes requested or ready for owner review. A human owns release authority.

## Application inference

Matrix AI chooses a task profile. Matrix LLM resolves eligible providers and OllaBridge serves an allowed endpoint. Do not mix chat subscription settings with runtime policy.

1. Filter by tenant, locality, consent, model capability and permitted tools. Honor any explicit model pin. If no provider qualifies, return unavailable.
2. Reserve a total deadline, tokens and cost ceiling. Prefer the least costly eligible profile meeting measured quality. A retry consumes the same budget.
3. Log requested and actual provider/model, selection reason, attempt, duration, tokens and redacted error class. Keep prompt bodies off by default. A streamed partial answer is a visible interruption, not permission to append a second provider response.
4. Escalate only if approved by policy and remaining budget. A local-only request must never cross the boundary. Cancel pending provider work when the client disconnects.

Test with two fakes and a network counter. A local timeout with no external consent yields zero hosted calls. A tenant-authorized retry makes at most one additional attempt and produces a single final answer. No model output grants authority.
