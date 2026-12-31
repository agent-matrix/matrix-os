# Running Matrix OS: the short version

Full details are in the [Space guide](hf-brain-space.md).

## Where things are

| What | Where |
| --- | --- |
| Dashboard | A private Hugging Face Docker Space |
| Tasks, chats, saved servers, list of sources | A Turso database |
| Passages for the knowledge search | A Qdrant cluster |
| Chat answers | OllaBridge when its key is set, otherwise the Matrix AI Space |
| AI activity figures | Langfuse |

## Using the overview

The sidebar stays visible on desktop. On smaller screens, open the menu at the top left. Choose **Classic overview** in that same menu to switch layouts for this session. Choose **Command center** to switch back.

- **System health** reports service checks. A refused probe is unverified. Check **Systems** for the separate GitHub workflow results.
- **Decisions** lists blocked checks, repairs and tasks awaiting verification. Open a task to inspect its history. A verifier's pass leaves merge and release decisions with the owner.
- **Agents** groups tasks by assigned engineer or verifier. The overview count covers assignments on open tasks. **Repositories** groups the targets recorded by task creators. Neither view checks online presence or live pull requests.
- **Agent activity** shows the newest 12 events visible to you, including operator actions. Open an event for the current task. **AI activity** shows separate Langfuse metrics for operators.

The task list starts with up to 100 records. A plus sign on a task or agent count means more records are available. Choose **Tasks → Load more tasks** to include the next page in the counts and groups.

## Settings of the Space

Set these under Settings → Variables and secrets. The Space restarts after each change. Keep the values out of this repository.

| Name | Needed for |
| --- | --- |
| `MATRIX_BRAIN_IDENTITIES` (secret) | Signing in: who has access, their role and token |
| `TURSO_DATABASE_URL`, `TURSO_AUTH_TOKEN` (secrets) | Keeping data when the Space restarts |
| `QDRANT_URL` (variable), `QDRANT_API_KEY` (secret) | Knowledge |
| `LANGFUSE_BASE_URL` (variable), `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` (secrets) | AI activity. Optional variable: `LANGFUSE_STORE_TEXT` (`true` stores the text of chats) |
| `OLLABRIDGE_API_KEY` (secret) | Chat through OllaBridge. Optional variables: `OLLABRIDGE_MODEL` (default `free-best`), `OLLABRIDGE_URL` |
| `HF_READ_TOKEN` (secret) | The finished command under Connectors: a Hugging Face token of the type Read |

To sign in, use the `operator` token from `MATRIX_BRAIN_IDENTITIES`.

## Prepare a server for the Terminal tab

Hugging Face lets a Space reach only ports 80, 443 and 8080, so the server must accept SSH on one of them. Port 80 is used below; use 8080 in the same way if 80 is taken. The server's cloud firewall must let that port in. Keep a working SSH window open until the end.

1. Accept only keys, then check that you can still sign in from a second window:

   ```bash
   printf 'PasswordAuthentication no\nChallengeResponseAuthentication no\n' | sudo tee /etc/ssh/sshd_config.d/00-keys-only.conf
   sudo sshd -t && sudo systemctl reload ssh
   sudo sshd -T | grep -i '^passwordauthentication'
   ```

2. See whether a program already uses the port. If it does, visitors from the internet will no longer reach that program:

   ```bash
   sudo ss -Hltnp 'sport = :80'
   ```

3. Forward the port to SSH, now and after every restart:

   ```bash
   sudo tee /etc/systemd/system/ssh-on-80.service >/dev/null <<'UNIT'
   [Unit]
   Description=Accept SSH on port 80 for Matrix OS
   After=network-online.target netfilter-persistent.service docker.service
   Wants=network-online.target
   [Service]
   Type=oneshot
   RemainAfterExit=yes
   ExecStart=/bin/sh -c 'iptables -t nat -C PREROUTING -p tcp --dport 80 -j REDIRECT --to-ports 22 2>/dev/null || iptables -t nat -A PREROUTING -p tcp --dport 80 -j REDIRECT --to-ports 22'
   [Install]
   WantedBy=multi-user.target
   UNIT
   sudo systemctl daemon-reload && sudo systemctl enable --now ssh-on-80
   systemctl is-active ssh-on-80
   ```

   The last line should be `active`.
4. Show the server's identity, then add the server in Terminal and compare the `SHA256` value:

   ```bash
   ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
   ```

To undo the forward:

```bash
sudo systemctl disable ssh-on-80
sudo rm /etc/systemd/system/ssh-on-80.service
sudo iptables -t nat -D PREROUTING -p tcp --dport 80 -j REDIRECT --to-ports 22
```

## Several terminals at once

Every connection opens its own tab. Switch between them freely: the others keep running, and a dot marks new output. **Servers** opens one more, up to five. **Disconnect** closes only the tab in view. **Ask the chat** sends the text you selected or, without a selection, the last 40 lines; you read the message before you send it.

## The MatrixLab sandbox

**Terminal → Sandbox → Open** starts a real shell in [MatrixLab](https://huggingface.co/spaces/ruslanmv/matrixlab), away from your servers. Its files are deleted when you disconnect.

It needs one shared secret, `MATRIX_LAB_KEY`, with the same value in both Spaces: Matrix OS and MatrixLab. Use at least 24 random characters. Without the key, MatrixLab is only the public demo.

Don't type passwords or other keys in the sandbox. An AI agent can use the same shell and the repository tests with this key; see the [MatrixLab guide](https://github.com/agent-matrix/matrixlab/blob/master/hf/README.md).

## Use the knowledge

Add a public GitHub repository, website or page under Knowledge and wait for "Ready". In Chat, leave "Use my knowledge" ticked. Press "Read again" when a source has changed. Leave very large repositories out: a source is limited to 20,000 passages.

## Update the dashboard

Merging into `master` does not update the Space. After a merge, upload a clean copy of that commit to it:

```bash
git archive --prefix=matrix-os/ HEAD | tar x -C /tmp
hf upload <owner>/<space> /tmp/matrix-os . --repo-type space
```

## What survives a restart

| Kept | Where |
| --- | --- |
| Settings and secrets of the Space | Hugging Face |
| Tasks, chats, saved servers, list of sources | Turso |
| Passages for the search | Qdrant |
| The forward on a server's port 80 | The `ssh-on-80` service on that server |

Not kept, on purpose: SSH keys and passwords, your sign-in, and open terminal sessions. Without the two `TURSO_` secrets, a restart of the Space also loses the second row.

## Claude Code

Open this repository in Claude Code and approve the `matrix-os` server once. It is defined in `.mcp.json` and needs only Python.

| Tool | Does | Needs a login |
| --- | --- | --- |
| `systems_status` | Live state of the systems and GitHub workflows | no |
| `run_tests` | Runs the test suite (after `pip install -e '.[dev]'`) | no |
| `dashboard_status` | Is the dashboard up | yes |
| `list_tasks`, `read_task` | Reads the task ledger | yes |
| `record_implementation` | Reports a finished commit, after your agreement | yes |
| `search_knowledge` | Searches the knowledge | yes |

For the tools with a login, set these before starting Claude Code: `MATRIX_OS_TOKEN` (the `claude-code` token from `MATRIX_BRAIN_IDENTITIES`, not the operator's) and `HF_TOKEN` (a Hugging Face read token). `MATRIX_OS_URL` is only needed for another address. In a Claude Code cloud environment, save them as network secrets for the Space's host instead: `X-Matrix-Token` for the first and `Authorization: Bearer` for the second.

The connector cannot merge, deploy, open a server or approve anything.

## All services

The Settings page lists every service that Matrix uses, what it is for, whether it answers, the names of its secrets, and a link to the place where it is managed. It never shows a value.

In Langfuse, open Tracing. Each answer of this dashboard's chat is named "Matrix OS chat", and one chat is one session under Sessions. Answers of the public chat are named "Matrix AI chat". Input and Output show the question and the answer when the variable `LANGFUSE_STORE_TEXT` is `true`, and "Text is not stored" otherwise. Keys, passwords, email addresses and long numbers are removed first, as far as patterns can find them. Matrix AI has the same variable in its own Space, and its chat page then tells visitors that chats are saved. Click a row to see the model, the time and any error. Entries named "GET /chat" are page visits recorded by older versions.

## Connectors

The Connectors page shows what answers the chat and how to connect assistants.

- **Models:** OllaBridge answers first and Matrix AI is the backup. The chat says who answered. Give Matrix OS its own OllaBridge key, so that it can be revoked alone.
- **Assistants:** press **Connect** next to Claude Code and paste the finished command into PowerShell or a terminal on your own computer, not on the server. The command takes its tokens from the Space's secrets `MATRIX_BRAIN_IDENTITIES` (the `claude-code` token) and `HF_READ_TOKEN`; only the operator can show it. The tools are at `/mcp`. If the command says that `matrix-os` already exists, run `claude mcp remove --scope user matrix-os` first.
- **ChatGPT** accepts only public addresses with OAuth or no sign-in, so it cannot connect to a private Space.

## In an incident

1. Open Overview. Check **Systems** for service and workflow problems and **Needs attention** for task issues.
2. Press **Get help** next to the problem. The chat gets the status, the known facts and safe first checks, and you decide whether to send it.
3. Run checks in Terminal, press **Ask the chat** (select text first to send only that). Nothing runs by itself: "Put in terminal" only types a command, and you press Enter.
4. Before a command that changes something, make sure you know how to undo it.
5. Afterwards, create a task for the lasting fix, so that the cause and the check are recorded.

If the chat does not answer either, the first checks for the Hub are `docker ps -a --filter name=matrix-hub`, `docker logs --tail 60 matrix-hub`, `df -h /` and `free -m`. If the dashboard itself is down, use your own SSH program and open Claude Code in this repository: `systems_status` works without the dashboard.

## When something fails

| You see | Do this |
| --- | --- |
| The sign-in is refused | Use the `operator` token; check `MATRIX_BRAIN_IDENTITIES` |
| "The task record can't be reached right now. Try again in a minute" | Check the Turso database and its token |
| "No SSH answer" | On the server: `systemctl status ssh-on-80`; then check the cloud firewall |
| "The server's identity has changed" | Do not connect until you know why. After a reinstall, remove the server and add it again |
| "Qdrant can't be reached" | Free clusters are suspended after a week without use: reactivate it in the Qdrant console |
| "Matrix AI is busy" | Wait a minute and send the message again |
