#!/usr/bin/env bash
# Starts PalmPad. The first run also installs what it needs.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

venv="${XDG_DATA_HOME:-$HOME/.local/share}/palmpad/venv"
if ! "$venv/bin/python" -c 'import aiohttp, segno' 2>/dev/null; then
  echo "First run: installing PalmPad's dependencies..."
  python3 -m venv "$venv"
  "$venv/bin/pip" install --quiet -r requirements.txt
fi
exec "$venv/bin/python" -m palmpad "$@"
