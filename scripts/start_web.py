#!/usr/bin/env python3
"""Start the FireBull web UI.

Thin launcher for scripts/webui.py so the package always has one known
entry point. Same env vars: WEBUI_PORT, WEBUI_HOST, WEBUI_TOKEN.

Run:  python scripts/start_web.py        (default http://127.0.0.1:3220)
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.webui import main  # noqa: E402

if __name__ == "__main__":
    main()
