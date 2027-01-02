# Instructions for AI coding assistants (Claude Code and others)

## Authorship of commits and pull requests

- Every commit and pull request is signed by the owner, **Ruslanmv**:
  `Ruslan Magana Vsevolodovna <contact@ruslanmv.com>`
  as both author and committer. Set it before committing:
  `git config user.name "Ruslan Magana Vsevolodovna"` and
  `git config user.email "contact@ruslanmv.com"`.
- Including Claude is **not allowed**: no `Claude` author or committer, no
  `Co-Authored-By: Claude …` or `Claude-Session:` trailers, and no
  "Generated with Claude Code" (or similar) lines in commit messages or
  pull request titles and descriptions.
- Pass the identity on every commit: cloud sessions can reset it to Claude.
  Check it before pushing with `git log --format='%an <%ae> / %cn' -1`.
- `.claude/settings.json` turns Claude Code's attribution off, and
  `.github/workflows/commit-authors.yml` fails a pull request whose commits credit
  Claude. Do not remove or weaken either.

## Working on Matrix OS with Claude Code

- The `matrix-os` MCP server loads from `.mcp.json` when Claude Code starts in this repository; approve it once. `systems_status` and `run_tests` need no login. The task and knowledge tools need the tokens described in `docs/OPERATIONS.md`.
- Use the `improve-matrix-os` skill for changes to the dashboard.
- Never merge to `master` or change the Space's settings without the owner's explicit approval. A merge deploys: `.github/workflows/integration.yml` sends every tested push on `master` to the Space.

## "Connect to Matrix OS" in a cloud session

When the owner asks this, never take a key from the chat. Ask for it with the secure credential form: the host is the Space's `*.hf.space` address, the header is `X-Matrix-Token` and the value is the one **Connectors → Claude Code on the web** copies. A private Space also needs a Hugging Face read token in `Authorization`, saved the same way. Then call `POST /mcp` on that host (`initialize`, `tools/list`, `matrix_status`). The dashboard shows the connection by itself. This role cannot approve, merge or deploy.
