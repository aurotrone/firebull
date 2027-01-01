#!/usr/bin/env bash
# Start the virtual desktop and its token-protected live view.
# All start logic lives in the agent's `desktop` tool.
# Usage: scripts/desktop.sh
set -u

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="$ROOT/.venv/bin/python"
[ -x "$PY" ] || PY=python3

cd "$ROOT"
"$PY" - <<'PY'
import json
import sys

from agent.env import load_env
from agent.tools import desktop

load_env()
started = desktop.start()
if not started.get("ok"):
    sys.exit(f"Desktop did not start: {json.dumps(started)}")
print(f"Desktop is up: DISPLAY={started['display']}")
view = desktop.view()
if not view.get("ok"):
    sys.exit(f"Live view did not start: {json.dumps(view)}")
print(f"Live view needs a token. Full link is in {view['login_link']}")
PY
