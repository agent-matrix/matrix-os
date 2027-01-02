---
title: Matrix OS Brain
emoji: 🧠
colorFrom: green
colorTo: indigo
sdk: docker
app_port: 7860
pinned: false
---

<p align="center">
  <img src="assets/logo.svg" alt="Matrix OS" width="440" />
</p>

<p align="center">
  <b>Coordinate AI agents and review their work.</b><br/>
  Assign a task, follow the repair and inspect the evidence before you decide what ships.
</p>

<p align="center">
  <a href="https://github.com/agent-matrix/matrix-os/actions/workflows/integration.yml"><img src="https://github.com/agent-matrix/matrix-os/actions/workflows/integration.yml/badge.svg" alt="Integration checks"/></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-Apache%202.0-blue.svg" alt="Apache 2.0 license"/></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/python-3.10%2B-3776AB.svg" alt="Python 3.10 or later"/></a>
</p>

<p align="center">
  <a href="#quickstart">Try the dashboard</a> ·
  <a href="#a-look-inside">Look inside</a> ·
  <a href="#connect-an-assistant">Connect an assistant</a> ·
  <a href="#people-and-permissions">Permissions</a> ·
  <a href="docs/OPERATIONS.md">Operator guide</a>
</p>

<p align="center">
  <a href="docs/screenshots/command-center-desktop.png"><img src="docs/screenshots/command-center-desktop.png" alt="Matrix OS overview with system health, four key figures, tasks that need attention and recent agent activity" width="1000"/></a>
  <br/><sub>The command center. All pictures show sample data.</sub>
</p>

## A look inside

<table>
  <tr>
    <td width="50%" valign="top">
      <a href="docs/screenshots/task-evidence.png"><img src="docs/screenshots/task-evidence.png" alt="A task that needs repair, with its commit and the history of work and checks"/></a>
      <p><b>See the evidence</b><br/>Every task shows who did the work, who checked it, the exact commit and what was found.</p>
    </td>
    <td width="50%" valign="top">
      <a href="docs/screenshots/connector-wizard.png"><img src="docs/screenshots/connector-wizard.png" alt="A wizard at step 3 of 4, with a button that copies the command for Claude Code"/></a>
      <p><b>Connect step by step</b><br/>A wizard shows one step at a time and confirms when the assistant has arrived.</p>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <a href="docs/screenshots/access.png"><img src="docs/screenshots/access.png" alt="The Access page with the owner, three engineers and three verifiers"/></a>
      <p><b>Know who has access</b><br/>People and assistants in one list, with their role and when they were last here.</p>
    </td>
    <td width="50%" valign="top">
      <a href="docs/screenshots/permissions.png"><img src="docs/screenshots/permissions.png" alt="Switches for one assistant: access, searching documents and asking for servers"/></a>
      <p><b>Stay in control</b><br/>One switch ends access at once. Others limit what an assistant may do.</p>
    </td>
  </tr>
</table>

## Which view should I use?

| What you want to do | Where to go |
|---|---|
| Assign work, check services or review a repair | Use the **[Command center](#command-center)** on desktop or mobile. |
| Connect Claude or another assistant | Open **[Connectors](#connect-an-assistant)** and press **Connect**. |
| Decide who may do what | Open **[Access](#people-and-permissions)**. |
| Keep the earlier dashboard layout | Choose **Classic overview** in the sidebar. You keep the same session, data and permissions. |
| Test how the kernel handles a goal, applies policy and records evidence | Run `make run` for the **[local admin console](#admin-console)**. It reads local runs. |

## Quickstart

To try the command center with a temporary task history, run these commands
from the repository root with Python 3.10 or later and Make installed.

```bash
make install
SAMPLE_ACTIVITY=1 .venv/bin/python scripts/preview_dashboard.py 7861
```

Open [127.0.0.1:7861](http://127.0.0.1:7861) and sign in with the operator token
printed in the terminal. In **Decisions**, select a task to see its history.

The preview uses sample tasks and AI metrics. **Systems** can check live services
and **Chat** can send messages to a configured provider. Keep the preview on
localhost and use sample inputs. Stop it with **Ctrl+C**.

## Command center

In the picture at the top, all six services respond, yet a voice search still
times out. **System health** reports service availability. **Needs attention**
shows which tasks need a repair or a check.

1. Select **Inspect** beside the timeout in **Needs attention** to read the verifier’s report.
2. Find the assigned engineer and verifier under **Agents**, or use **Repositories** to see related work.
3. After the engineer records a fix, open **Decisions → Pending** to find the task. The verifier can now check the new commit.

**Agent activity** links recent events to their tasks. The agent count reflects
assignments on open tasks. An assigned agent may be offline.

A verifier’s **Passed** result applies to the recorded work. Check GitHub CI
on the current commit separately. The owner decides whether to merge or deploy.

### Mobile

Below 1024 px, the top-left menu button opens the same navigation that stays
visible on desktop. Select a section to close the drawer. Choose **Classic
overview** to use the previous layout for this session, or **Command center**
to switch back.

<p align="center">
  <a href="docs/screenshots/command-center-mobile.png"><img src="docs/screenshots/command-center-mobile.png" alt="Matrix OS on three phones: the overview, the connectors and a wizard step" width="900"/></a>
  <br/><sub>Overview, connectors and a wizard on a phone</sub>
</p>

## Connect an assistant

Open **Connectors** and press **Connect**. The Claude wizards end with a live check.

| Assistant | What you need |
|---|---|
| Claude Code on the web | A chat at claude.ai/code and the key you copy in the wizard |
| Claude Code on your computer | PowerShell on Windows, or a terminal on Mac and Linux |
| Claude app | A custom connector with the address and keys from the wizard |
| Another assistant | A program that can send its own header. It gets its own name and key |
| ChatGPT | Not possible while the dashboard is private |

Assistants can read the system status and their tasks, and search your documents
if you allow it. They can't deploy or approve their own work. To run a command on
a server, an engineer has to ask. You approve each request with your own server
login, and the access ends after the time you choose.

## People and permissions

| | Owner | Engineer | Verifier |
|---|:-:|:-:|:-:|
| Create and cancel tasks | ✓ | – | – |
| Record finished work | – | ✓ | – |
| Check finished work | – | – | ✓ |
| Search documents | ✓ | If allowed | If allowed |
| Run commands on a server | ✓ | With approval | – |
| Manage people, keys and connectors | ✓ | – | – |

- **New keys are shown once.** Only a digest of them is stored.
- **Turning access off works at once.** It ends logins, remembered browsers and server access.
- **Sensitive steps ask again.** Showing a key or changing access needs your password or key.
- **Changes are recorded.** The owner can't be locked out from this page.

The [operator guide](docs/OPERATIONS.md#access) has the details.

## Private hosted collaboration gateway

The root [Dockerfile](Dockerfile) starts the authenticated dashboard on port
`7860`. Operators assign work, engineers record a commit and verifiers report
their findings against that commit. The gateway keeps the task history and
leaves the local kernel’s `/api/run` endpoint disabled.

- [Operator guide](docs/OPERATIONS.md) covers the overview, terminal sessions, knowledge sources and optional Langfuse metrics.
- [Operator sign-in](docs/OPERATIONS.md#operator-sign-in) explains how to add email and password access while keeping existing keys working.
- [Private Space setup](docs/hf-brain-space.md) covers identities, storage and the task API.

## Why governed autonomy

Matrix OS separates planning, authorization, execution and verification.
The [architecture](docs/architecture.md) describes how independent services
fit together. The local kernel models these roles in a single process.

| Component | Responsibility |
|---|---|
| Matrix AI | Propose a plan for a goal. |
| Matrix Guardian | Decide which capabilities the plan may use. |
| Matrix Treasury | Set a budget for authorized work. |
| GitPilot | Propose code changes within the allowed paths. |
| MatrixLab | Check the result in isolation. |
| Matrix Context | Retain relevant evidence and outcomes. |
| People | Review high-risk actions and decide what ships. |

The [Living Matrix maintenance pilot](docs/maintenance-v2.md) tests recovery
after an interrupted run with an offline fixture. A production rollout still
requires authenticated services and independent verification.

## Built for the enterprise

| Capability | What you can inspect |
|---|---|
| Task history | The [collaboration gateway](docs/hf-brain-space.md) records assignments, implementation commits and verification reports. |
| Human review | The [governance kernel](docs/governance-kernel.md) can pause a plan for approval or stop a run. |
| Policy as code | [Versioned policies](policies/) define risk levels, capabilities and denied actions. |
| Evidence | [Contracts](contracts/) define the plan, grants and evidence bundle for a run. |
| Code review | The [GitPilot workflow](docs/ai-coder-workflow.md) requests a dry run before any patch is applied. |

See the [roadmap](docs/roadmap.md) for planned work on tenancy, audit exports
and release certification.

---

## The kernel

The `matrix_os/` package implements the loop in-process with replaceable
components. By default, the local executor simulates steps and records results
so you can inspect policy decisions and evidence without changing a repository.

<p align="center">
  <img src="assets/superintelligence.svg" alt="The Matrix OS loop from observing a goal through planning, governance, execution, verification and learning" width="900"/>
</p>

After `make install`, check the policy for a proposed patch and try a simulated run.

```bash
.venv/bin/matrix-os policy "apply a code patch and run tests"
.venv/bin/matrix-os run "read and inspect the repository"
```

With the default policies, the first command returns `require_sandbox` without
executing the patch. The second prints a run ID, a decision and an evidence ID.

| Stage | Module | Contract emitted |
|---|---|---|
| Plan | `planner.py` | [`plan-ir`](contracts/plan-ir.schema.json) |
| Govern | `governance.py` · `policy.py` | [`policy-grant`](contracts/policy-grant.schema.json) |
| Fund | `treasury.py` | [`budget-grant`](contracts/budget-grant.schema.json) |
| Execute | `executor.py` | step results |
| Verify | `verifier.py` | [`evidence-bundle`](contracts/evidence-bundle.schema.json) |
| Remember / Learn | `memory.py` | [`memory-event`](contracts/memory-event.schema.json) |

### CLI

| Command | Purpose |
|---|---|
| `matrix-os run "<goal>" [--approve] [--repo URL --path P]` | Run the full governed loop; `--repo` delegates code steps to GitPilot (dry-run). |
| `matrix-os policy "<goal>"` | Show the governance decision without executing. |
| `matrix-os coder health \| dry-run` | Exercise the GitPilot AI-coder boundary. |
| `matrix-os serve [--host --port]` | Serve the console + backend API (auto port fallback). |
| `matrix-os eval` / `metrics` / `dashboard` | Eval suite / run metrics / console data snapshot. |
| `matrix-os validate` / `doctor` | Self-check contracts / report config. |

Backend API (via `matrix-os serve`): `GET /data.json`, `GET /api/health`,
`GET /api/metrics`, `POST /api/run {goal}`.

---

## AI coder — GitPilot (default)

When a run specifies a repository and Guardian grants `fs.apply_patch`, the
kernel can ask [GitPilot](https://github.com/ruslanmv/gitpilot) for a dry run
through `POST /repair`. If GitPilot is unreachable, the executor records a
simulation. Check the step details for a patch before starting a review.

See **[ADR 0001](docs/adr/0001-gitpilot-default-coder.md)** and the full
**[AI coder workflow](docs/ai-coder-workflow.md)** (cast, 12-step repair flow,
`dry_run`/`draft_pr`/`apply` modes, fail-closed rules, OllaBridge-only model
access). The `repair-plan` ↔ `repair-response` contracts are enforced and tested.

---

## Admin console

Use the [local kernel console](frontend/README.md) when developing the kernel.
For example, after running the goal above, inspect the run in **Overview**.
Start the console from the repository root after `make install`.

```bash
make run
```

Open the URL printed in the terminal. The server defaults to
[127.0.0.1:8080](http://127.0.0.1:8080) and tries the next free port if needed.
Keep it on localhost because it exposes the unauthenticated `/api/run` endpoint.

The console reads `/data.json` and can show built-in examples for missing data.
For a static snapshot, run `make dashboard` and then
`python3 -m http.server 8080 --bind 127.0.0.1 --directory frontend`.

[Local overview](docs/screenshots/overview.png) ·
[AI Coder](docs/screenshots/ai-coder.png) ·
[Approval screen](docs/screenshots/ai-coder-approval.png) ·
[System settings](docs/screenshots/system.png)

---

## Contracts

Explicit JSON Schemas let every service evolve independently. All are validated
by `matrix-os validate` and in CI.

| Contract | Purpose |
|---|---|
| `plan-ir` | Structured plan from Matrix AI. |
| `policy-grant` | Guardian's decision and granted capabilities. |
| `budget-grant` | Treasury's spend/runtime limits. |
| `evidence-bundle` | Logs, artifacts, and proofs emitted after execution. |
| `memory-event` | Typed, scoped write into the memory plane. |
| `agent-card` | Agent identity, capabilities, and safety profile. |
| `repair-plan` / `repair-response` | The SelfRepair ↔ GitPilot AI-coder boundary. |
| `eval-report` | Output of the behavioural eval suite. |

---

## Governance & safety

Governance is a safety **constitution** plus executable **policies**
(`policies/`). The engine maps every plan to exactly one decision:

```
allow · allow_with_limits · require_sandbox · require_human_approval · deny · emergency_stop
```

Defaults are secure: shell is denied unless capability-granted, secrets never
reach sandboxes, network is off in sandbox mode, self-modification is PR-only,
every run emits evidence, and an emergency stop can disable all effectful
workflows. See [governance kernel](docs/governance-kernel.md) and the
[safety constitution](docs/safety-constitution.md).

---

## Project layout

```text
matrix-os/
├── matrix_os/            # the kernel package
│   ├── kernel.py         # the governed-autonomy loop
│   ├── policy.py         # fail-closed policy engine
│   ├── planner.py governance.py treasury.py executor.py verifier.py
│   ├── memory.py         # memory plane + learning from outcomes
│   ├── brain_server.py   # authenticated collaboration gateway
│   ├── brain_ui.py       # desktop and mobile command center
│   ├── brain_people.py   # people, roles and permissions
│   ├── server.py         # local kernel API and admin console
│   ├── contracts.py http_client.py dashboard.py metrics.py evals.py cli.py
│   └── adapters/         # service seams: base · http · gitpilot · context
├── contracts/            # JSON Schemas (the wire contracts)
├── policies/             # executable governance
├── workflows/  agents/   # workflow definitions + agent-role manifests
├── evals/                # behavioural eval suite
├── frontend/             # local kernel console
├── assets/               # brand (logo.svg, logo-mark.svg)
├── compose/  k8s/        # deployment profiles
├── docs/                 # architecture, governance, memory, ADRs
├── tests/                # pytest suite
├── Makefile  pyproject.toml
```

---

## Development

| Target | Action |
|---|---|
| `make install` | Create `.venv`, install kernel + dev deps (uv if available, else pip). |
| `.venv/bin/python scripts/preview_dashboard.py` | Preview the command center with sample tasks on port 7861. |
| `.venv/bin/python scripts/readme_screenshots.py` | Take the pictures in this README again (needs Playwright). |
| `make run` | Start the local kernel API and admin console on port 8080 with automatic port fallback. |
| `make goal GOAL="…"` | Run the governed loop once for a goal. |
| `make test` | Run the test suite. |
| `make validate` / `make eval` / `make evals` | Contracts / eval suite / full CI parity. |
| `make dashboard` | Refresh `frontend/data.json` for static hosting. |
| `make clean` / `make distclean` | Remove caches+state / also remove `.venv`. |

Runtime state (`.matrix/`), the virtualenv (`.venv/`), and build artifacts are
git-ignored.

---

## Documentation

- [Operator guide](docs/OPERATIONS.md) · [Private Space setup](docs/hf-brain-space.md)
- [Architecture](docs/architecture.md) · [Execution loop](docs/execution-loop.md)
- [Governance kernel](docs/governance-kernel.md) · [Safety constitution](docs/safety-constitution.md)
- [Memory system](docs/memory-system.md)
- [AI coder workflow](docs/ai-coder-workflow.md) · [ADR 0001 — GitPilot default coder](docs/adr/0001-gitpilot-default-coder.md)
- [Run the Living Matrix pilot end to end](docs/living-matrix-pilot.md) · [Living Matrix maintenance pilot](docs/maintenance-v2.md) · [Roadmap](docs/roadmap.md)

### Research

The Matrix BIOS research — the paper, models, benchmarks, datasets, and training
toolkit — lives in its own repository:
**[agent-matrix/matrix-research](https://github.com/agent-matrix/matrix-research)**.

---

## License

[Apache-2.0](LICENSE), unless a referenced upstream component states otherwise.

<p align="center"><sub>Matrix OS — governed autonomy for the Agent-Matrix superintelligence stack.</sub></p>
