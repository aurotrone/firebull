"""Overnight run + morning report.

Backlog lives in workspace/overnight_backlog.txt (one task per line). At night
the scheduler runs `night_plan()` which starts each task as a job, one at a
time, with a token budget. At 08:00 `morning_report()` sends a summary of
done/failed jobs to the owner and clears the backlog.
"""
import json
import os
import time

from agent import jobs, notify, usage
from agent.paths import WS, SHOTS

BACKLOG = WS / "overnight_backlog.txt"
STATE = WS / "overnight_state.json"


def add_task(task):
    task = (task or "").strip()
    if not task:
        return {"ok": False, "error": "Empty task."}
    WS.mkdir(parents=True, exist_ok=True)
    with BACKLOG.open("a", encoding="utf-8") as handle:
        handle.write(task + "\n")
    return {"ok": True}


def backlog():
    if not BACKLOG.exists():
        return []
    return [line.strip() for line in BACKLOG.read_text().splitlines() if line.strip()]


def _token_budget():
    try:
        return int(os.environ.get("OVERNIGHT_TOKEN_BUDGET") or 0)
    except ValueError:
        return 0


def _max_tasks():
    try:
        return int(os.environ.get("OVERNIGHT_MAX_TASKS") or 0)
    except ValueError:
        return 0


def night_plan():
    tasks = backlog()
    max_tasks = _max_tasks()
    if max_tasks > 0:
        tasks = tasks[:max_tasks]
    started = []
    budget = _token_budget()
    baseline_tokens = usage.today().get("tokens", 0) if budget else 0
    for task in tasks:
        if budget:
            used = usage.today().get("tokens", 0) - baseline_tokens
            if used >= budget:
                break
        meta = jobs.start(task, chat_id="overnight")
        if not meta:
            continue
        started.append(meta["id"])
        # Run one by one: wait for this job to finish before starting the next.
        job_id = meta["id"]
        while True:
            fresh = jobs.read(job_id)
            if not fresh or fresh.get("status") not in ("queued", "running"):
                break
            time.sleep(5)
    # Backlog is cleared only after the run is done.
    try:
        BACKLOG.write_text("", encoding="utf-8")
    except Exception:
        pass
    try:
        STATE.write_text(json.dumps({"started": started, "at": time.time()}, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    return {"ok": True, "started": started, "count": len(started)}


def _overnight_jobs():
    cutoff = time.time() - 14 * 3600
    out = []
    for meta in jobs.recent(200):
        if meta.get("chat_id") != "overnight":
            continue
        if float(meta.get("created") or 0) < cutoff:
            continue
        out.append(meta)
    return out


def morning_report():
    metas = _overnight_jobs()
    if not metas:
        text = "Overnight: koi job nahi chala."
        notify.send(text)
        # clear backlog (already cleared in night_plan, but safe)
        try:
            BACKLOG.write_text("", encoding="utf-8")
        except Exception:
            pass
        return {"ok": True, "text": text}
    done = [m for m in metas if m.get("status") == "done"]
    failed = [m for m in metas if m.get("status") not in ("done", "cancelled")]
    cancelled = [m for m in metas if m.get("status") == "cancelled"]
    lines = [f"Overnight report: {len(done)}/{len(metas)} done."]
    if done:
        lines.append("Done: " + "; ".join((m.get("task") or "")[:60] for m in done[:5]))
    if failed:
        lines.append("Failed: " + "; ".join((m.get("error") or m.get("task") or "")[:60] for m in failed[:5]))
    if cancelled:
        lines.append(f"Cancelled: {len(cancelled)}")
    text = "\n".join(lines)
    # Attach screenshots taken during the overnight run, if any.
    try:
        started_at = 0.0
        if STATE.exists():
            started_at = float(json.loads(STATE.read_text()).get("at") or 0)
        if SHOTS.exists() and started_at:
            for shot in sorted(SHOTS.glob("*.png")):
                try:
                    if shot.stat().st_mtime >= started_at - 60:
                        notify.photo(str(shot), "Overnight screenshot")
                except OSError:
                    pass
    except Exception:
        pass
    notify.send(text)
    try:
        BACKLOG.write_text("", encoding="utf-8")
    except Exception:
        pass
    return {"ok": True, "text": text, "done": len(done), "failed": len(failed)}