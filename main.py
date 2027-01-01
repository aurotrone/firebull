"""Entry point: run the agent on one task.

Usage:
    python main.py "open example.com and tell me the title"
    python main.py --list-tools
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from agent import registry, snapshots
from agent.env import load_env
from agent.llm import LLM, LLMError
from agent.loop import run


def main():
    parser = argparse.ArgumentParser(description="Autonomous agent (Phase 1)")
    parser.add_argument("task", nargs="*", help="Task for the agent")
    parser.add_argument("--max-steps", type=int, default=40)
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--no-snapshot", action="store_true")
    parser.add_argument("--yes", action="store_true", help="Approve risky actions without asking (terminal runs only)")
    args = parser.parse_args()

    load_env()

    if not args.no_snapshot:
        snapshots.init()
    errors = registry.boot()
    for filename, error in errors.items():
        print(f"[warn] {filename} failed to load:\n{error}", file=sys.stderr)

    if args.list_tools:
        for tool in registry.TOOLS.values():
            print(f"- {tool['name']}: {tool['description']}")
        return

    from agent import policy

    if args.yes:
        policy.set_approver(lambda what: True)
    else:
        # No chat in a terminal run: ask on the terminal instead of silently allowing.
        def _ask(what):
            try:
                reply = input(f"Approve? {what}\n[haan/na] ").strip()
            except EOFError:
                return False
            from agent import consent
            return consent.parse(reply) is True

        policy.set_approver(_ask)

    if not args.task:
        parser.error("Give a task.")

    try:
        llm = LLM()
    except LLMError as error:
        print(f"Error: {error}", file=sys.stderr)
        sys.exit(1)

    print(f"Model: {llm.model} @ {llm.base_url}")
    print(f"Tools: {', '.join(sorted(registry.TOOLS))}\n")
    try:
        answer = run(" ".join(args.task), max_steps=args.max_steps, llm=llm)
    except LLMError as error:
        print(f"Error: {error}", file=sys.stderr)
        sys.exit(1)
    print("\n=== ANSWER ===\n" + answer)


if __name__ == "__main__":
    main()
