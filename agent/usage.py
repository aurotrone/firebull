"""Cost and token tracking for LLM calls.

Every successful LLM call writes one line to workspace/usage.log:
    <unix_timestamp> <tokens>
Tokens are 0 when the API did not report them. The module reads that log for
on-demand or daily reports.
"""
import time
from datetime import datetime

from agent.paths import WS

LOG = WS / "usage.log"


def record(tokens=0):
    """Write one call record. Never raises."""
    try:
        WS.mkdir(parents=True, exist_ok=True)
        with LOG.open("a", encoding="utf-8") as handle:
            handle.write(f"{time.time():.0f} {int(tokens or 0)}\n")
    except Exception:
        pass


def _rows():
    if not LOG.exists():
        return []
    out = []
    for line in LOG.read_text(errors="replace").splitlines():
        parts = line.split()
        if len(parts) >= 2:
            try:
                out.append((float(parts[0]), int(parts[1])))
            except ValueError:
                continue
        elif len(parts) == 1:
            try:
                out.append((float(parts[0]), 0))
            except ValueError:
                continue
    return out


def today():
    """Calls and tokens since midnight local time."""
    start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    rows = [row for row in _rows() if row[0] >= start]
    return {"calls": len(rows), "tokens": sum(tokens for _, tokens in rows)}


def report(period="today"):
    data = today() if period == "today" else {"calls": len(_rows()), "tokens": sum(t for _, t in _rows())}
    return {"ok": True, "period": period, "calls": data["calls"], "tokens": data["tokens"],
            "text": f"{period}: {data['calls']} calls, {data['tokens']} tokens"}


def reset():
    try:
        LOG.unlink(missing_ok=True)
    except Exception:
        pass
    return {"ok": True}
