"""Lead tool: boss-worker multi-agent."""
import os

from agent import boss, jobs
from agent.registry import register
from agent.text import first_line


@register(
    "lead",
    "Break a big task into sub-tasks and run each as a parallel worker job. "
    "Tracks progress on the shared board (workspace/board.md). Returns worker job ids.",
    {
        "type": "object",
        "properties": {
            "task": {"type": "string", "description": "The big task to split."},
            "wait": {"type": "boolean", "description": "Wait in background and report when all workers finish. Default true."},
        },
        "required": ["task"],
    },
)
def lead_tool(args):
    task = (args.get("task") or "").strip()
    if not task:
        return {"ok": False, "error": "Task is empty."}
    parent_id = jobs.current()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "")
    workers = boss.lead(task, chat_id=chat_id, parent_job_id=parent_id)
    ids = [w["id"] for w in workers]
    if args.get("wait", True):
        boss.wait_and_report(parent_id, ids, chat_id=chat_id)
    return {
        "ok": bool(workers),
        "parent_task_id": parent_id,
        "workers": [{"id": w["id"], "task": first_line(w.get("task", ""), 80)} for w in workers],
        "board": "workspace/board.md",
    }
