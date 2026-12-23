#!/usr/bin/env bash
# Re-record docs/demo.gif against made-up sessions. Needs vhs (brew install vhs).
# Nothing from your real HOME is read: htv runs with HOME pointed at a temp dir.
set -euo pipefail
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
WORK="$(cd "$(mktemp -d)" && pwd -P)"  # resolved, so cwds match what lsof reports
export HOME="$WORK/home" XDG_CONFIG_HOME="$WORK/home/.config"
export PATH="$REPO/bin:$WORK/bin:$PATH"

python3 "$REPO/docs/demo/make_fixtures.py" "$HOME"

# Stand-in "claude" and "pi" processes so two sessions show as live.
mkdir -p "$WORK/bin"
ln -s "$(command -v sleep)" "$WORK/bin/claude"
ln -s "$(command -v sleep)" "$WORK/bin/pi"
(cd "$HOME/code/api-server" && exec claude 600) &
(cd "$HOME/code/infra/terraform" && exec pi 600) &
trap 'kill $(jobs -p) 2>/dev/null; rm -rf "$WORK"' EXIT

cd "$REPO" && vhs docs/demo/demo.tape
