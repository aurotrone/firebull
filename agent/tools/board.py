"""Board tool: read or update the shared multi-agent board."""
from agent import board
from agent.registry import register


@register(
    "board",
    "Read or update the shared agent board (workspace/board.md). action 'read' (default), 'update' with job_id/status/note.",
    {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["read", "update", "clear"]},
            "job_id": {"type": "integer"},
            "status": {"type": "string"},
            "note": {"type": "string"},
            "task": {"type": "string"},
        },
    },
)
def board_tool(args):
    action = (args.get("action") or "read").strip().lower()
    if action == "read":
        return {"ok": True, "board": board.read()}
    if action == "clear":
        board.clear()
        return {"ok": True}
    board.update(args.get("job_id") or 0, args.get("status") or "status",
                 note=args.get("note") or "", task=args.get("task") or "")
    return {"ok": True, "board": board.read()}
