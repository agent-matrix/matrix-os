# Public repository map

[Architecture](MASTER-ARCHITECTURE.md) · Proposed v1.0

Read top to bottom within a wave. An ID is stable across revisions. LM-001 provides the fixture first. A listed dependency is an integration prerequisite, not authorization to modify another repository. Each row links to the repository’s own planning draft. Missing numbers are intentionally outside this public view.

| ID | Wave | Repository | Responsibility | Requires | Review |
|---|---|---|---|---|---|
| LM-001 | 1 | agent-matrix/matrix-os | Coordinate one verified maintenance run | Fixture first | [PR 14](https://github.com/agent-matrix/matrix-os/pull/14) |
| LM-002 | 1 | agent-matrix/matrix-infra | Pin the integration test environment | LM-001 | [PR 5](https://github.com/agent-matrix/matrix-infra/pull/5) |
| LM-003 | 1 | agent-matrix/matrix-guardian | Bind policy decisions to an approved plan | LM-001 | [PR 6](https://github.com/agent-matrix/matrix-guardian/pull/6) |
| LM-004 | 1 | agent-matrix/matrix-treasury | Enforce a finite budget per run | LM-001 | [PR 11](https://github.com/agent-matrix/matrix-treasury/pull/11) |
| LM-007 | 1 | agent-matrix/matrix-architect | Compile authorized plans deterministically | LM-001, LM-003 | [PR 5](https://github.com/agent-matrix/matrix-architect/pull/5) |
| LM-008 | 1 | agent-matrix/matrix-runtime | Persist and resume workflow state | LM-001, LM-002 | [PR 5](https://github.com/agent-matrix/matrix-runtime/pull/5) |
| LM-009 | 1 | agent-matrix/matrix-hive-driver | Dispatch approved work graphs once | LM-001, LM-003, LM-004, LM-007, LM-008 | [PR 3](https://github.com/agent-matrix/matrix-hive-driver/pull/3) |
| LM-015 | 1 | agent-matrix/catalog | Define a maintained collection with consent | LM-001 | [PR 104](https://github.com/agent-matrix/catalog/pull/104) |
| LM-016 | 1 | agent-matrix/matrixhub-db | Reconcile catalog records and counts | LM-015 | [PR 11](https://github.com/agent-matrix/matrixhub-db/pull/11) |
| LM-023 | 1 | agent-matrix/matrix-definitions | Version the enterprise solution contract | LM-001, LM-003 | [PR 8](https://github.com/agent-matrix/matrix-definitions/pull/8) |
| LM-026 | 1 | agent-matrix/a2a-validator | Test delegation interoperability | LM-001 | [PR 1](https://github.com/agent-matrix/a2a-validator/pull/1) |
| LM-033 | 1 | agent-matrix/.github | Standardize cross-repository handoffs | LM-001 | [PR 1](https://github.com/agent-matrix/.github/pull/1) |
| LM-044 | 1 | ruslanmv/LangReplay | Replay a redacted regression independently | LM-001 | [PR 4](https://github.com/ruslanmv/LangReplay/pull/4) |
| LM-045 | 1 | ruslanmv/ollabridge | Expose deterministic local inference routing | LM-001 | [PR 64](https://github.com/ruslanmv/ollabridge/pull/64) |
| LM-046 | 1 | ruslanmv/hello-mcp | Calibrate the MCP health harness | LM-001 | [PR 1](https://github.com/ruslanmv/hello-mcp/pull/1) |
| LM-010 | 1 | agent-matrix/matrixlab | Verify MCP behavior independently | LM-001, LM-046 | [PR 27](https://github.com/agent-matrix/matrixlab/pull/27) |
| LM-014 | 1 | agent-matrix/matrix-hub | Expose version-specific capability evidence | LM-010, LM-015, LM-016 | [PR 40](https://github.com/agent-matrix/matrix-hub/pull/40) |
| LM-006 | 1 | agent-matrix/matrix-ai | Ground plans in capabilities and evidence | LM-001, LM-014 | [PR 12](https://github.com/agent-matrix/matrix-ai/pull/12) |
| LM-047 | 1 | ruslanmv/mcp-inspector-server | Test approved MCP targets reproducibly | LM-046 | [PR 2](https://github.com/ruslanmv/mcp-inspector-server/pull/2) |
| LM-005 | 2 | agent-matrix/matrix-context | Keep verified procedures separate from episodes | LM-001, LM-010 | [PR 6](https://github.com/agent-matrix/matrix-context/pull/6) |
| LM-012 | 2 | agent-matrix/matrixlink | Delegate bounded work between agents | LM-001, LM-003, LM-004, LM-026 | [PR 2](https://github.com/agent-matrix/matrixlink/pull/2) |
| LM-013 | 2 | agent-matrix/matrix-llm | Route inference with explicit provider policy | LM-001, LM-045 | [PR 5](https://github.com/agent-matrix/matrix-llm/pull/5) |
| LM-017 | 2 | agent-matrix/mcp_ingest | Normalize incoming manifests without losing origin | LM-015 | [PR 24](https://github.com/agent-matrix/mcp_ingest/pull/24) |
| LM-018 | 2 | agent-matrix/matrix-python-sdk | Expose typed discovery and verification results | LM-014 | [PR 5](https://github.com/agent-matrix/matrix-python-sdk/pull/5) |
| LM-019 | 2 | agent-matrix/matrix-cli | Make the first working MCP call reproducible | LM-018, LM-046 | [PR 12](https://github.com/agent-matrix/matrix-cli/pull/12) |
| LM-020 | 2 | agent-matrix/matrix-protocol-helper | Review desktop installation requests | LM-014, LM-019 | [PR 13](https://github.com/agent-matrix/matrix-protocol-helper/pull/13) |
| LM-027 | 2 | agent-matrix/mcp-template | Provide a testable MCP starter template | LM-010, LM-015 | [PR 1](https://github.com/agent-matrix/mcp-template/pull/1) |
| LM-028 | 2 | agent-matrix/MatrixShell | Preview shell commands before execution | LM-019 | [PR 4](https://github.com/agent-matrix/MatrixShell/pull/4) |
| LM-034 | 2 | agent-matrix/design | Specify accessible terminal chat states | LM-014 | [PR 1](https://github.com/agent-matrix/design/pull/1) |
| LM-043 | 2 | ruslanmv/SelfRepair | Turn a reproducible failure into a repair draft | LM-010, LM-044 | [PR 25](https://github.com/ruslanmv/SelfRepair/pull/25) |
| LM-011 | 2 | agent-matrix/matrix-maintainer | Schedule the maintained MCP pilot | LM-010, LM-015, LM-043, LM-047 | [PR 23](https://github.com/agent-matrix/matrix-maintainer/pull/23) |
| LM-048 | 2 | ruslanmv/mcp-postgre-server | Verify a read-only database capability | LM-010, LM-015, LM-047 | [PR 2](https://github.com/ruslanmv/mcp-postgre-server/pull/2) |
| LM-049 | 2 | ruslanmv/gmail-mcp-server | Verify mailbox discovery without sending email | LM-010, LM-015, LM-047 | [PR 1](https://github.com/ruslanmv/gmail-mcp-server/pull/1) |
| LM-050 | 2 | ruslanmv/teams-mcp-server | Verify tenant-scoped Teams reads | LM-010, LM-015, LM-047 | [PR 6](https://github.com/ruslanmv/teams-mcp-server/pull/6) |
| LM-051 | 2 | ruslanmv/watsonx-rag-mcp-server | Verify cited retrieval on a synthetic corpus | LM-010, LM-015, LM-047 | [PR 1](https://github.com/ruslanmv/watsonx-rag-mcp-server/pull/1) |
| LM-021 | 3 | agent-matrix/matrix-hub-admin | Review evidence behind maintained listings | LM-011, LM-014 | [PR 10](https://github.com/agent-matrix/matrix-hub-admin/pull/10) |
| LM-022 | 3 | agent-matrix/matrix-system | Provide a compatible system client | LM-001, LM-018 | [PR 6](https://github.com/agent-matrix/matrix-system/pull/6) |
| LM-024 | 3 | agent-matrix/matrix-designer | Translate a customer goal into reviewable requirements | LM-023 | [PR 6](https://github.com/agent-matrix/matrix-designer/pull/6) |
| LM-025 | 3 | agent-matrix/matrix-builder | Build a reproducible solution bundle | LM-023, LM-024 | [PR 25](https://github.com/agent-matrix/matrix-builder/pull/25) |
| LM-030 | 3 | agent-matrix/network.matrixhub | Attach evidence to agent profiles | LM-014, LM-026 | [PR 21](https://github.com/agent-matrix/network.matrixhub/pull/21) |
| LM-031 | 3 | agent-matrix/agent-matrix.github.io | Publish a reproducible public walkthrough | LM-014, LM-019 | [PR 3](https://github.com/agent-matrix/agent-matrix.github.io/pull/3) |
| LM-041 | 3 | ruslanmv/agent-generator | Generate an agent from an approved solution | LM-023, LM-025 | [PR 29](https://github.com/ruslanmv/agent-generator/pull/29) |
| LM-029 | 3 | agent-matrix/watsonx-agent-creator | Export a reviewed watsonx configuration | LM-023, LM-041 | [PR 1](https://github.com/agent-matrix/watsonx-agent-creator/pull/1) |
| LM-042 | 3 | ruslanmv/gitpilot | Implement one scoped repository change | LM-041, LM-043 | [PR 81](https://github.com/ruslanmv/gitpilot/pull/81) |
| LM-032 | 4 | agent-matrix/agent-matrix-whitepaper | Define the multi-agent evaluation protocol | LM-001, LM-044 | [PR 1](https://github.com/agent-matrix/agent-matrix-whitepaper/pull/1) |
