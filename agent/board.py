"""Shared board file for multi-agent work.

Every job writes its status to workspace/board.md so the lead agent and the
owner can see who is doing what.
"""
import time

from agent.paths import WS

BOARD = WS / "board.md"
_lock = None
try:
    import threading

    _lock = threading.Lock()
except Exception:
    _lock = None


def _ensure():
    WS.mkdir(parents=True, exist_ok=True)
    if not BOARD.exists():
        BOARD.write_text("# FireBull board\n\n", encoding="utf-8")


def update(job_id, status, note="", task=""):
    """Upsert one job's status line on the board."""
    _ensure()
    if _lock:
        _lock.acquire()
    try:
        lines = BOARD.read_text(encoding="utf-8").splitlines()
        # Remove existing line for this job
        prefix = f"- job {job_id}:"
        lines = [line for line in lines if not line.strip().startswith(prefix)]
        stamp = time.strftime("%H:%M:%S")
        task_bit = f" — {task[:60]}" if task else ""
        note_bit = f" | {note}" if note else ""
        lines.append(f"- job {job_id}: {status} ({stamp}){task_bit}{note_bit}")
        BOARD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    finally:
        if _lock:
            _lock.release()


def read():
    _ensure()
    return BOARD.read_text(encoding="utf-8")


def clear():
    _ensure()
    BOARD.write_text("# FireBull board\n\n", encoding="utf-8")
