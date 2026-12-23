#!/usr/bin/env bash
# Runs PalmPad from this folder on Linux and macOS, for working on it. The first run,
# and any run after the dependencies changed, installs what it needs.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

venv="${XDG_DATA_HOME:-$HOME/.local/share}/palmpad/venv"
if ! cmp -s pyproject.toml "$venv/pyproject.toml"; then
  echo "Installing what PalmPad needs. This takes about a minute."
  python3 -m venv "$venv"
  "$venv/bin/pip" install --quiet --editable .
  cp pyproject.toml "$venv/pyproject.toml"
fi
exec "$venv/bin/python" -m palmpad "$@"
