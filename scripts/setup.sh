#!/usr/bin/env bash
# FireBull Agent setup: venv, Python packages, Playwright and Chromium.
# The browser tool and the web eval tasks need Playwright + Chromium.
set -euo pipefail
cd "$(dirname "$0")/.."

if [ -n "${PYTHON:-}" ]; then
  PY="$PYTHON"
elif [ -x .venv/bin/python ]; then
  PY=".venv/bin/python"
else
  PY="python3"
fi
if [ ! -d .venv ] && [ "$PY" = "python3" ]; then
  "$PY" -m venv .venv
  PY=".venv/bin/python"
fi
# shellcheck disable=SC1091
if [ -x .venv/bin/activate ]; then . .venv/bin/activate; fi
"$PY" -m pip install --upgrade pip
pip install -r requirements-dev.txt

# --with-deps needs root for the system libraries. Without root, fall back to
# the plain browser download (use scripts/fetch_browser_libs.py for the libs).
if ! "$PY" -m playwright install --with-deps chromium; then
  echo "playwright --with-deps failed (no root?). Trying the plain browser download."
  "$PY" -m playwright install chromium
fi

"$PY" - <<'PY'
try:
    from playwright.sync_api import sync_playwright
except Exception as error:
    raise SystemExit("Playwright is still missing: %s" % error)
pw = sync_playwright().start()
browser = pw.chromium.launch()
browser.close()
pw.stop()
print("Playwright + Chromium ready.")
PY

echo "Setup done. Next: cp .env.example .env and put your LLM key in .env"
