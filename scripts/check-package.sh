#!/usr/bin/env bash
# Install Matrix OS as a user does (no -e) in a clean venv and use it from an
# empty directory.
set -euo pipefail
REPO=$(cd "$(dirname "$0")/.." && pwd); TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
python3 -m venv "$TMP/venv"
mkdir "$TMP/src" "$TMP/work"
(cd "$REPO" && git archive HEAD) | tar -x -C "$TMP/src"
"$TMP/venv/bin/pip" install --quiet "$TMP/src"
rm -rf "$TMP/src"
cd "$TMP/work"
env -u MATRIX_OS_HOME "$TMP/venv/bin/matrix-os" validate
env -u MATRIX_OS_HOME "$TMP/venv/bin/matrix-os" run "read and inspect the repository"
test -d "$TMP/work/.matrix"   # state lands in the working directory
echo "package check passed"
