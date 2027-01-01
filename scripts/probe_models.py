#!/usr/bin/env python3
"""Find a model on your endpoint that can call tools.

    python scripts/probe_models.py --list
    python scripts/probe_models.py z-ai/glm-5.3-flash qwen/qwen4-35b-a3b --write

--write saves the first model that returns a tool call into .env (LLM_MODEL).
"""
import json
import os
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent.env import load_env

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "open_url",
            "description": "Open a web page",
            "parameters": {
                "type": "object",
                "properties": {"url": {"type": "string"}},
                "required": ["url"],
            },
        },
    }
]


def post(path, payload, timeout=60):
    request = urllib.request.Request(
        os.environ["LLM_BASE_URL"] + path,
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={"Authorization": "Bearer " + os.environ["LLM_API_KEY"], "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def main():
    load_env()
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    write = "--write" in sys.argv

    if "--list" in sys.argv:
        for model in post("/models", None)["data"]:
            print(model["id"])
        return

    winner = None
    for model in args:
        body = {
            "model": model,
            "messages": [{"role": "user", "content": "Open example.com now."}],
            "tools": TOOLS,
            "max_tokens": 200,
            "temperature": 0.2,
        }
        try:
            message = post("/chat/completions", body)["choices"][0]["message"]
            calls = message.get("tool_calls") or []
            name = calls[0]["function"]["name"] if calls else "-"
            print(f"{model}: tool_calls={len(calls)} first={name}", flush=True)
            if calls and winner is None:
                winner = model
        except Exception as error:
            print(f"{model}: FAILED {type(error).__name__}: {str(error)[:120]}", flush=True)

    if not winner:
        print("No model with tool support found.")
        return
    print("Selected:", winner)
    if write:
        env_file = Path(__file__).resolve().parent.parent / ".env"
        lines = env_file.read_text().splitlines()
        env_file.write_text("\n".join(f"LLM_MODEL={winner}" if l.startswith("LLM_MODEL=") else l for l in lines) + "\n")
        print("Wrote LLM_MODEL to .env")


if __name__ == "__main__":
    main()
