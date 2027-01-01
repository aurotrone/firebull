"""Consolidate tool: memory consolidation."""
from agent import consolidate
from agent.registry import register


@register(
    "consolidate",
    "Consolidate long-term memory: summarize old jobs, merge duplicate facts, archive low-value old facts.",
    {"type": "object", "properties": {}},
)
def consolidate_tool(args):
    return consolidate.run()
