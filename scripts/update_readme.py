#!/usr/bin/env python3
"""Fill the README tool list from the live registry.

Usage: python scripts/update_readme.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from agent import registry  # noqa: E402

START = "<!-- tools:start -->"
END = "<!-- tools:end -->"


def main():
    registry.load_tools()
    names = sorted(registry.TOOLS)
    block = "\n".join([START, f"**{len(names)} tools** (count from the registry):", "",
                       ", ".join(f"`{name}`" for name in names), END])
    path = ROOT / "README.md"
    text = path.read_text(encoding="utf-8")
    if START not in text or END not in text:
        raise SystemExit("README.md has no tools markers")
    head, rest = text.split(START, 1)
    _old, tail = rest.split(END, 1)
    path.write_text(head + block + tail, encoding="utf-8")
    print(f"README tools list updated: {len(names)} tools")


if __name__ == "__main__":
    main()
