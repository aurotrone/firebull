"""Boss-worker multi-agent.

A lead agent breaks a big task into sub-tasks, starts one worker job per
sub-task (each with parent_task_id pointing at the lead job), writes status to
the shared board, and waits until all workers finish.
"""
import json
import threading
import time

from agent import jobs, notify
from agent.llm import LLM, LLMError
from agent.text import clip


def _plan_subtasks(task):
    """Ask the LLM to split the task. Falls back to [task]."""
    try:
        llm = LLM()
    except Exception:
        return [task]
    prompt = (
        "Split this big task into 2-5 small independent sub-tasks. "
        "Reply ONLY as a JSON array of short strings, no prose.\n\nTask: " + clip(task, 800)
    )
    try:
        message = llm.chat([{"role": "user", "content": prompt}], tools=None)
        content = (message.get("content") or "").strip()
    except LLMError:
        return [task]
    # Extract JSON array
    start = content.find("[")
    end = content.rfind("]")
    if start >= 0 and end > start:
        try:
            rows = json.loads(content[start : end + 1])
            if isinstance(rows, list) and rows:
                out = [str(x).strip() for x in rows if str(x).strip()]
                if out:
                    return out[:5]
        except ValueError:
            pass
    # Fallback: split by newlines/bullets
    lines = [line.strip().lstrip("-*0123456789. ").strip() for line in content.splitlines()]
    lines = [line for line in lines if line]
    return lines[:5] if lines else [task]


def lead(task, chat_id="", parent_job_id=None):
    """Start a lead job's workers. Returns list of worker job metas."""
    subtasks = _plan_subtasks(task)
    started = []
    for sub in subtasks:
        meta = jobs.start(sub, chat_id=chat_id, parent_task_id=parent_job_id)
        if meta:
            started.append(meta)
    try:
        from agent import board

        board.update(parent_job_id or 0, "leading", note=f"{len(started)} workers started", task=task)
    except Exception:
        pass
    return started


def wait_and_report(parent_job_id, worker_ids, chat_id="", timeout=None):
    """Background: poll until all workers done (or timeout), then notify with combined answers."""
    if timeout is None:
        try:
            timeout = int(__import__("os").environ.get("BOSS_TIMEOUT") or 600)
        except ValueError:
            timeout = 600

    def _run():
        ids = list(worker_ids)
        deadline = time.time() + timeout
        while time.time() < deadline:
            metas = [jobs.read(jid) for jid in ids]
            if all(m and m.get("status") not in ("queued", "running") for m in metas):
                break
            time.sleep(5)
        metas = [jobs.read(jid) for jid in ids]
        done = [m for m in metas if m and m.get("status") == "done"]
        failed = [m for m in metas if m and m.get("status") not in ("done", "cancelled")]
        cancelled = [m for m in metas if m and m.get("status") == "cancelled"]
        parts = [f"Lead job {parent_job_id}: {len(done)}/{len(ids)} workers done."]
        if done:
            answers = []
            for m in done:
                result = (m.get("result") or "").strip()
                if result:
                    answers.append(f"- worker {m.get('id')}: {result[:300]}")
            if answers:
                parts.append("Worker answers:\n" + "\n".join(answers))
        if failed:
            parts.append("Failed: " + ", ".join(str(m.get("id")) for m in failed))
        if cancelled:
            parts.append(f"Cancelled: {len(cancelled)}")
        text = "\n".join(parts)
        try:
            notify.send(text)
        except Exception:
            pass
        try:
            from agent import board

            board.update(parent_job_id or 0, "done" if not failed else "partial",
                        note=f"{len(done)}/{len(ids)} done", task="")
        except Exception:
            pass

    threading.Thread(target=_run, daemon=True).start()