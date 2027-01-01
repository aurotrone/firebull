"""Usage tool: how many LLM calls and tokens were used."""
from agent import usage
from agent.registry import register


@register(
    "usage",
    "Report LLM usage: calls and tokens. action 'today' (default) for today, 'all' for all time, 'reset' to clear.",
    {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["today", "all", "reset"]},
        },
    },
)
def usage_tool(args):
    action = (args.get("action") or "today").strip().lower()
    if action == "reset":
        return usage.reset()
    period = "all" if action == "all" else "today"
    return usage.report(period)
