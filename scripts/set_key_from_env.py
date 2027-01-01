#!/usr/bin/env python3
"""Write the model settings into .env from project secrets.

Looks for LLM_API_KEY, LLM_BASE_URL, LLM_MODEL in the environment and updates .env.
It never prints a value.
"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = ROOT / ".env"
KEYS = ["LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL", "DEEPSEEK_API_KEY", "DEEPSEEK_BASE_URL", "DEEPSEEK_MODEL"]


def main():
    values = {key: os.environ[key] for key in KEYS if os.environ.get(key)}
    if not values:
        print("No LLM secrets found. Add LLM_API_KEY in Settings -> Project settings -> Secrets.")
        return 1

    lines = ENV_FILE.read_text().splitlines() if ENV_FILE.exists() else []
    seen = set()
    output = []
    for line in lines:
        name = line.split("=", 1)[0].strip() if "=" in line else ""
        if name in values:
            output.append(f"{name}={values[name]}")
            seen.add(name)
        else:
            output.append(line)
    for name in KEYS:
        if name in values and name not in seen:
            output.append(f"{name}={values[name]}")
    ENV_FILE.write_text("\n".join(output) + "\n")
    print("Updated .env for: " + ", ".join(sorted(values)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
