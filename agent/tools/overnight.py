"""Overnight tool."""
from agent import overnight
from agent.registry import register


@register(
    "overnight",
    "Overnight run. action 'add' adds a task to tonight's backlog, 'list' shows backlog, "
    "'run' starts all backlog tasks now, 'report' sends the morning summary now.",
    {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["add", "list", "run", "report"]},
            "task": {"type": "string"},
        },
        "required": ["action"],
    },
)
def overnight_tool(args):
    action = (args.get("action") or "list").strip().lower()
    if action == "add":
        return overnight.add_task(args.get("task") or "")
    if action == "list":
        return {"ok": True, "backlog": overnight.backlog()}
    if action == "run":
        return overnight.night_plan()
    if action == "report":
        return overnight.morning_report()
    return {"ok": False, "error": "unknown action"}
