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

- When the owner says "Connect to Matrix OS", or asks how the systems are doing, use the `connect-matrix-os` skill. Never take a key from the chat.

## Releasing

1. Work on `ultimate` and push there.
2. Create the next version with `release.py` from [github-tools](https://github.com/ruslanmv/github-tools): `python3 -B release.py create --apply agent-matrix/matrix-os --name "Ruslan Magana Vsevolodovna" --email contact@ruslanmv.com`. It makes one clean commit on a `dev-v…` branch and prints the pull request link.
3. Give the owner that link. The owner opens and merges the pull request.
4. After the merge, check the `deploy` job, the live page and that the saved data is still there. Then run `release.py sync --apply agent-matrix/matrix-os` **before** the next commit on `ultimate`, or the next `create` stops.
