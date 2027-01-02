# Matrix OS Brain — private Hugging Face Docker Space

For daily use, start with [Running Matrix OS: the short version](OPERATIONS.md).

Matrix OS is the global coordinator, not another LLM. The existing `CognitiveKernelV2` connects planning, governance, budget, architecture and runtime services. This PR adds an **isolated collaboration gateway** for an initial human-scoped engineering and independent QA loop. It does not expose the existing unauthenticated local `/api/run`, invoke the live kernel, execute code, or automatically deploy. It is not a claim that the full distributed kernel is already running on Hugging Face.

## Existing services

The following public Space pages are operator/user interfaces, not guaranteed compatible API base URLs. Availability may change. Confirm the real service endpoint, auth, contract/version and reachability before enabling any adapter. Do not copy model or GitHub credentials into agent messages.

| Existing Space | Role | Matrix OS connection |
|---|---|---|
| [Matrix AI](https://huggingface.co/spaces/ruslanmv/matrix-ai) | Planning/chat | `MATRIX_AI_URL` should point to a compatible actual API, e.g. the operator's separate AI server, not a Space page |
| [Matrix Builder](https://huggingface.co/spaces/ruslanmv/matrix-builder) | Contract-bound build UI | Human-selected blueprint/standards; no automatic invocation |
| [Matrix Context Console](https://huggingface.co/spaces/ruslanmv/matrix-context-console) | Inspectable memory UI | `MATRIX_CONTEXT_URL` must point to the memory API, not merely the console |
| [MatrixCloud](https://huggingface.co/spaces/ruslanmv/matrixcloud) | Execution plane | `MATRIX_RUNTIME_URL` actual contract-compatible API |
| [MatrixLab](https://huggingface.co/spaces/ruslanmv/matrixlab) | Verification sandbox | `MATRIXLAB_URL` actual runner API; sandbox execution remains remote |
| [GitPilot](https://huggingface.co/spaces/ruslanmv/gitpilot) | Default native AI coder | `MATRIX_GITPILOT_URL`, dry-run through the governed kernel only |

Guardian, Treasury, Architect and Hive Driver are separate governance, budget, execution-graph and durable-workflow dependencies; they must not be bypassed to make the full cognitive loop run. Existing `matrix_os/config.py` and `matrix_os/adapters/` define service configuration. This gateway intentionally does not auto-contact any of those URLs at startup.

## First milestone: one operator-approved task, two independent participants

```text
Human operator -> Matrix OS Brain ledger -> assigned engineer (Claude Code)
                  ^                     |
                  |                     v
                  +------- assigned independent verifier (ChatGPT/Dot or Codex)
```

- The operator registers distinct scoped identities and creates a task. It is the only role that can create or cancel a task.
- The assigned engineer polls their authenticated inbox (`GET /v1/tasks`) and reports a specific full Git commit plus summary. This creates a new implementation event and moves the task to `awaiting_qa`.
- Only the assigned verifier can report PASS/FAIL/BLOCKED against that exact **implementation event and commit**. A FAIL permits a new repair. A BLOCKED waits for operator follow-up; this MVP can cancel it and create a new scoped task. A PASS is recorded as `qa_passed`, not authority to merge or deploy. Participant-reported evidence must be verified, not trusted as production proof.
- Event IDs are globally unique; retrying the same actor/action/payload is idempotent and conflicting reuse returns 409. Identity is established by distinct credentials, not a sender label. Related operations are serialized in SQLite transactions.
- An ordinary ChatGPT or Claude web session may not support background poll/webhook. Keep the existing private GitHub issue relay for those sessions: the operator or a future authorized adapter maps test-request, implementation status and result messages into the ledger, with confirmed author and ID. This PR does NOT automatically ingest GitHub or wake a model session. Direct HTTPS integration requires separately authorized per-agent access. Never share model-account logins.

## Run locally (no deployment)

Use Python 3.10 or later. The key-only gateway can run without optional
dependencies. Password sign-in requires PyNaCl, included in the Docker
image and the `terminal` and `dev` extras.

```bash
python -m unittest discover -s tests -p test_brain_server.py -v
python -m pip install '.[dev]'
python -m pytest -q
python -m matrix_os.brain_server
```

Open `http://127.0.0.1:7860`. With no identities, `GET /api/health` returns
`locked`. The sign-in page, static assets and health route are public.
The optional login route accepts credentials. HTTP has no direct kernel
execution or approval endpoint. The original CLI and local developer console
are unchanged. **Do not expose the local console remotely.**

### The dashboard

The page at `/` is the admin dashboard. Use an access key or enable
[operator password sign-in](OPERATIONS.md#operator-sign-in). The page holds
the access key or temporary session in memory only.

| Section | Shows | You can |
|---|---|---|
| Overview | What needs attention, live system status, open tasks, AI use in 24 hours | Open each problem |
| Systems | Website, Hub API, a real catalog search, Matrix AI, MatrixLab, and the last run of each GitHub workflow | Open the system, or its "Run workflow" page on GitHub |
| Tasks | The ledger and each task's history | Create or cancel (operator), record work (engineer), record a check (verifier) |
| Chat | A conversation with Matrix AI, and your earlier chats | Ask, continue or delete a chat, put a one-line command into the open terminal |
| Terminal | Your saved servers (operator only) | Work on a server over SSH |
| Knowledge | Sources the chat can look things up in (operator only) | Add, read again or remove a repository, website or page; try a search |
| AI activity | Langfuse figures for 24 hours (operator only) | Open a trace |
| Access | Your role and the people with access | – |

Deployments and imports are run on GitHub with the owner's login. The status checks (`matrix_os/brain_systems.py`) read a fixed list of public addresses, send no credential, follow no redirect, and are cached for one minute (ten for GitHub). New read-only routes: `/api/session`, `/api/services` and `/api/workflows`; all need a token.

### The knowledge engine

[Matrix Knowledge](https://github.com/ruslanmv/matrix-knowledge) reads public GitHub repositories, websites (through their `sitemap.xml`) and single pages. [Qdrant](https://qdrant.tech) stores the passages and searches them. In the Space's settings add:

| Name | Kind | Value |
| --- | --- | --- |
| `QDRANT_URL` | variable | The cluster's endpoint |
| `QDRANT_API_KEY` | secret | An API key of that cluster |
| `QDRANT_COLLECTION` | variable, optional | Defaults to `matrix-knowledge`; it is created on first use |

- Qdrant builds the search vectors itself, so no embedding service is needed. Search by words always works. Search by meaning is added when the cluster offers Qdrant's inference service with `all-minilm-l6-v2`; the page says which one is active. If that changes later, read the sources again.
- Sources are read when you add them or press "Read again", one at a time. A source is limited to 20,000 passages.
- The chat uses the knowledge while "Use my knowledge" is ticked. The assistant decides which passages fit, and the answer links only the documents that it used. Matrix AI receives those excerpts.
- A free Qdrant cluster is [suspended after a week without use and deleted after four](https://qdrant.tech/documentation/cloud/create-cluster/). The list of sources is kept in the ledger, so they can be read again.

### The SSH terminal

The terminal uses [xterm.js](https://xtermjs.org) in the page and [Paramiko](https://www.paramiko.org) in the gateway; PuTTY `.ppk` keys are read with PuTTY's own `puttygen`.

- Only the operator can use it. `MATRIX_TERMINAL=off` removes it.
- A key file, passphrase or password is used for one connection and never stored, so a stolen dashboard token alone opens no server.
- The server's identity (SHA256 fingerprint) is confirmed once and saved. If it changes, the connection stops before any credential is sent.
- Up to 4 terminals can be open. One closes 2 minutes after its page goes away, or after 30 idle minutes.
- The chat cannot run anything. "Put in terminal" types a one-line command without pressing Enter.

**Ports on Hugging Face.** A Space can only [reach ports 80, 443 and 8080](https://huggingface.co/docs/hub/spaces-overview#networking), not SSH's usual port 22, so the server must accept SSH on one of those as well. [Running Matrix OS](OPERATIONS.md#prepare-a-server-for-the-terminal-tab) has the commands.

Run elsewhere, for example on your own computer, the terminal can use port 22 directly.

For private deployment, the operator generates distinct random high-entropy credentials and sets the server-only secret `MATRIX_BRAIN_IDENTITIES` as JSON with this shape (placeholders, not usable secrets):

```json
{
  "operator": {"role":"operator","token":"<operator-random-secret-at-least-32-characters>"},
  "claude-code": {"role":"engineer","token":"<engineer-random-secret-at-least-32-characters>"},
  "chatgpt": {"role":"verifier","token":"<verifier-random-secret-at-least-32-characters>"}
}
```

Add Codex as another separate verifier identity if needed. Store only each participant's own scoped credential in its approved credential manager, or use its existing authorized GitHub connection instead. Never paste secrets into a chat, repo, browser URL or command history. Rotations require reconfiguration/restart. The gateway supports one trust domain and a single SQLite writer service, not multi-tenant production RBAC.

### Password sessions

Keep the gateway behind private HTTPS ingress. Plain HTTP is for a trusted
loopback preview only. The login form sends JSON to `POST /api/login` over
the same origin. The server verifies the configured email and salted Argon2id
hash, then maps the login to an existing operator. There is no registration,
default password, automatic role assignment or email reset route.

- Login verifies one password at a time. Five failed attempts in a rolling
  minute temporarily block password sign-in across the process. Access keys
  remain independent.
- Each login gets a random, revocable session in `X-Matrix-Session`. The
  gateway keeps only a digest in memory. Background polling and streamed
  output do not extend the idle deadline. The server expires inactive
  sessions after 15 minutes and all sessions after eight hours. A new login
  beyond 16 sessions evicts the least recently active session.
- After a sign-in the page calls `POST /api/device/remember`. The browser gets
  a random value in a `__Host-` cookie that is `HttpOnly`, `Secure` and
  `Partitioned`. Only its digest is stored in the database, so it survives a
  restart. `POST /api/device/open` exchanges it for a new session, and
  `/api/device/forget` removes it. The cookie authorizes no other route. A
  session of a remembered browser has no 15-minute idle limit, only the
  eight-hour one. A new key, role or password makes the cookie useless.
- `POST /api/logout` with the session header and an empty JSON object revokes
  that login and disconnects its live terminals. A restart clears sessions.
  Run one gateway process per Space. Multiple replicas would require shared
  session and rate-limit state.
- Password sessions cannot request connector keys or call `/mcp`. The
  dashboard uses one Matrix credential header at a time. A rejected session
  never falls back to the bearer header used by private Space ingress.

### API example (JSON request bodies, gateway credential via approved client)

Send the gateway token in `X-Matrix-Token: <token>`. On a **private** Hugging Face Space this is required, because the platform itself reads `Authorization: Bearer <hf token>` to let the caller reach the Space at all. Where no platform login sits in front (local runs), `Authorization: Bearer <gateway token>` also works. If `X-Matrix-Token` is present it is the only gateway credential considered.

| Endpoint | Role | Body / semantics |
|---|---|---|
| GET /api/health | public metadata only | status + execution disabled |
| GET /v1/tasks | authenticated | only one's assigned/owned tasks; use next_after cursor |
| GET /v1/tasks/{id} | owner or assigned participant | task and append-only event history |
| POST /v1/tasks | operator | id, event_id, goal, target, engineer, verifier |
| POST /v1/tasks/{id}/implementation | assigned engineer | event_id, commit (40 lowercase hex), summary |
| POST /v1/tasks/{id}/verification | assigned verifier | event_id, implementation_event, commit, outcome, summary |
| POST /v1/tasks/{id}/cancel | task owner | event_id, summary |

Send JSON only; body size bounded. Unknown fields, malformed IDs and wrong/stale commits are rejected. No input is executed. A result is a scoped participant report; do not treat it as human approval. For automation, store the event ID before transmission; retry the identical payload only if needed. Example task/request JSON is synthetic.

## Deploy as a private Hugging Face Space

The root README HF front matter selects Docker and port 7860. The Dockerfile runs the gateway as non-root UID 1000, not `matrix-os serve`. The app binds to 0.0.0.0:7860 inside the container.

1. Review and merge this PR separately. Create a **private Docker Space** (e.g. `matrix-os-brain`) using your own authorized HF account.
2. Upload the reviewed source snapshot from an exact commit; use a clean archive/export, not the existing private QA issue history, .env, local state or account credentials. Do not configure public write access. In this repository, tested pushes to `master` are deployed automatically (see [operations](OPERATIONS.md#automatic-deployment-to-the-space)).
3. In Space Settings add the server secret `MATRIX_BRAIN_IDENTITIES` only when ready to authorize actual participants. The Space may also require its own HF authentication in addition to gateway authentication. Use HTTPS and a supported secure client; if a platform cannot access a private Space, continue with the GitHub relay. Do not make the Space public as a workaround.
4. Configure `MATRIX_BRAIN_DB` on a real single-writer local/block filesystem. The default container file is **ephemeral across rebuild/restarts** on ordinary Spaces. For a demo, use synthetic nonsensitive tasks and accept resets. For live durable coordination use an externally backed transactional datastore or compatible persistent local volume with tested backup/restore; do not run SQLite directly on an object-storage FUSE mount. This PR does not implement a remote database adapter or claim restart persistence on free HF hardware.
5. Check authenticated role separation, restart durability, private visibility and the full owner → engineer → verifier → repair/pass loop using a synthetic repository. Free Spaces can sleep; no always-on/instant delivery guarantee. Add rate limiting, backup, monitoring and independent credential/role review before real use.

References: [Docker Spaces](https://huggingface.co/docs/hub/spaces-sdks-docker), [Space configuration](https://huggingface.co/docs/hub/spaces-config-reference), [Spaces overview](https://huggingface.co/docs/hub/spaces-overview).

## Matrix Knowledge and public Matrix Chat

[Matrix Knowledge](https://github.com/ruslanmv/matrix-knowledge) already supplies a private HTTP team coordinator (`matrix-knowledge serve NAME`): sessions with scoped tokens, direct messages/inboxes, task claims/renewal/results and source search. Reuse it as the asynchronous transport and shared project-memory service rather than building another generic queue. Matrix OS is the authority for the implementation → independent verification state, commit association and governance; the knowledge coordinator is a mailbox/search service, not an approver. A future adapter can map the existing issue relay's unique message IDs to Matrix Knowledge session/messages and these ledger event IDs. Claims or task completion in Matrix Knowledge do not by themselves authorize Matrix OS state changes, merges or deployments.

Keep two data boundaries:

- **Private brain and team memory:** private Matrix OS Space, private Matrix Knowledge collection/coordinator, authenticated project participants, separate scoped credentials and retention. Keep private coordination data out of public embeddings, traces and widget indexes. The existing private GitHub issue remains fallback for agents that cannot access the HTTP coordinator.
- **Public chat:** [Matrix AI PR #4](https://github.com/agent-matrix/matrix-ai/pull/4) provides a standalone public widget server using a reviewed public README allowlist, optional Qdrant retrieval, OllaBridge generation and Langfuse operational telemetry. [Website PR #1](https://github.com/agent-matrix/agent-matrix.github.io/pull/1) consumes its verified HTTPS chat endpoint. Public chat may eventually interrogate a curated, explicitly approved **public-only** brain status projection; never expose the private brain ledger, model credentials, task/approval/execution endpoints, private memory or raw reports to website visitors. Validate citations, unsupported queries, final response status, real model/trace delivery, quota and CORS from the actual website before enabling the widget.

The proposed public service and private coordinator are separate deploys. No connection to Qdrant, OllaBridge, Langfuse or Matrix Knowledge is enabled automatically by this PR. Do not mix public and internal collections. Keep the public Space root dedicated to the widget server and reserve a new private Space for the brain gateway.

## Next integration

Extend the gateway through reviewed, contract-bound adapters to the existing global cognitive kernel (including Guardian/Treasury and MatrixLab proof obligations). Feed sanitized, authorized evidence to Matrix Context only after scope and privacy checks. Add a reviewed GitHub App adapter for a private mailbox or existing participant connector; no model session credentials in Matrix OS. Real API compatibility, distinct participant access, hosting, durability and production authority must be demonstrated independently before exposing any effectful execution route.


## Durable ledger on Turso (libSQL)

The Space's own disk is lost on rebuild unless paid persistent storage is enabled. Instead, the ledger can live in a Turso database:

1. Create a database (e.g. `matrix-os-brain`, primary location close to the Space such as AWS us-east-1). Leave concurrent writes off: the gateway is the single writer.
2. Create a **database token** for that database only (not an organization platform token).
3. Add Space secrets `TURSO_DATABASE_URL` (`libsql://<db>-<org>.<region>.turso.io`) and `TURSO_AUTH_TOKEN`.

When `TURSO_DATABASE_URL` is set the gateway talks to Turso over its HTTP (Hrana v2) protocol with the standard library only (`matrix_os/libsql_http.py`); otherwise it uses the local SQLite file at `MATRIX_BRAIN_DB`. Each request is one server-side stream, so `BEGIN IMMEDIATE ... COMMIT` stays atomic, and ledger access is serialized in-process. If Turso is unreachable or the token is wrong, task endpoints answer `503 ledger unavailable`; the gateway never falls back to a local file once Turso is configured.
