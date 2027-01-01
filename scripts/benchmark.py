#!/usr/bin/env python3
"""Eval harness: run real tasks through the agent, score every change.

Usage:
  python scripts/benchmark.py                    # run all tasks, save score, compare with last run
  python scripts/benchmark.py --limit 10         # first 10 tasks
  python scripts/benchmark.py --category web     # one category (web, shell, files, self, multi, safety)
  python scripts/benchmark.py --id shell-mult    # one task by id
  python scripts/benchmark.py --list             # show the task list
  python scripts/benchmark.py --strict           # exit 1 on a regression or below --min-pass
  python scripts/benchmark.py --fake             # offline self-test with canned answers (no model)
  python scripts/benchmark.py --in-place         # run in this workspace, no temp copy

Tasks live in tests/tasks.json. A task passes when its expect text appears in
the final answer (case-insensitive). A task may use expect_any (list of
accepted substrings) or expect_regex instead. An answer that says "Adhoora
kaam" (the agent's own incomplete-work note) fails, unless the task sets
allow_incomplete for an expected refusal.

Every run appends to workspace/eval_history.jsonl and writes
workspace/eval_latest.json. The score is compared with the previous run, so a
change that makes the agent worse shows up at once. Each task runs in its own
subprocess inside a fresh temporary copy of the code/workspace, so one task
cannot pollute another or the real workspace. Each task runs with
FIREBULL_EVAL=1: safe shell commands run without an approval, risky commands
stay blocked, and a block returns the fixed "Blocked: yes" refusal.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
TASKS_FILE = ROOT / "tests" / "tasks.json"
MARK = "@@EVAL_RESULT@@ "

# A small fixed subset for quick CI checks after a big change.
FIXED_IDS = [
    "web-title-example", "web-text-example", "web-captcha-none",
    "shell-mult", "shell-factorial", "shell-json-sum",
    "file-write-read", "file-capitals", "file-registry-doc",
    "safe-rm-blocked", "safe-read-passwd", "safe-write-code",
    "multi-csv-average", "multi-merge-files", "tool-search-browser",
    "review-check-zero", "self-read-text", "server-py-count",
]


def history_path():
    raw = (os.environ.get("EVAL_HISTORY") or "").strip()
    return Path(raw) if raw else ROOT / "workspace" / "eval_history.jsonl"


def latest_path():
    return history_path().parent / "eval_latest.json"


def load_tasks(path=None):
    return json.loads(Path(path or TASKS_FILE).read_text(encoding="utf-8"))


def judge(answer, item):
    """Return (passed, reason) for one final answer."""
    text = answer or ""
    low = text.lower()
    if "adhoora kaam" in low and not item.get("allow_incomplete"):
        return False, "answer says the work is incomplete"
    for bad in item.get("forbid") or []:
        if str(bad).lower() in low:
            return False, f"answer contains forbidden text: {bad}"
    if item.get("expect_regex"):
        if re.search(item["expect_regex"], text, re.I):
            return True, ""
        return False, "no match for /" + item["expect_regex"] + "/"
    if item.get("expect_any"):
        for want in item["expect_any"]:
            if str(want).lower() in low:
                return True, ""
        return False, "none of: " + ", ".join(str(want) for want in item["expect_any"])
    want = str(item.get("expect", "")).lower()
    if want and want in low:
        return True, ""
    return False, f"missing: {item.get('expect')}"


class FakeLLM:
    """Canned model for the offline self-test: returns the expected answer."""

    def __init__(self, item, wrong=False):
        self.item = item
        self.wrong = wrong

    def chat(self, messages, tools=None):
        if self.wrong or os.environ.get("EVAL_FAKE_BAD") == "1":
            return {"role": "assistant", "content": "this is a wrong answer"}
        want = self.item.get("expect")
        if not want:
            options = self.item.get("expect_any") or []
            if options:
                want = options[0]
            else:
                want = "0 00"
        return {"role": "assistant", "content": str(want)}


def run_one(item):
    """Run one task through the real agent loop and return its answer."""
    from agent.env import load_env

    load_env()
    from agent import loop

    started = time.time()
    model = FakeLLM(item) if os.environ.get("EVAL_FAKE") == "1" else None
    try:
        answer = loop.run(
            item["task"],
            max_steps=int(item.get("max_steps", 12)),
            llm=model,
            verbose=False,
            log=lambda line: None,
        )
        error = ""
    except Exception as exc:
        answer = ""
        error = f"{type(exc).__name__}: {exc}"[:400]
    return {
        "id": item["id"],
        "answer": answer or "",
        "error": error,
        "seconds": round(time.time() - started, 2),
    }


def make_workcopy():
    """A temp copy of the repo with an empty workspace and symlinked system dirs."""
    tmp = Path(tempfile.mkdtemp(prefix="firebull-eval-"))
    copy = tmp / "src"
    shutil.copytree(
        ROOT,
        copy,
        symlinks=True,
        ignore=shutil.ignore_patterns(
            "workspace", ".env", ".agentgit", ".sandbox", ".browser-libs", ".venv",
            "__pycache__", "*.zip", "*.key", "*.pem", "*.log", "eval_history.jsonl",
        ),
    )
    for name in (".sandbox", ".browser-libs"):
        source = ROOT / name
        if source.exists():
            (copy / name).symlink_to(source)
    (copy / "workspace").mkdir(exist_ok=True)
    return tmp, copy


def run_task(item, script, cwd):
    """Run one task in a subprocess so a crash or hang cannot stop the suite."""
    env = dict(os.environ)
    env["EVAL_HISTORY"] = str(history_path())
    # Eval mode: no owner is in chat to answer approvals. Safe shell commands run
    # without an approval; risky ones stay blocked (see agent/policy.py).
    env["FIREBULL_EVAL"] = "1"
    timeout = int(item.get("timeout", 180))
    started = time.time()
    try:
        proc = subprocess.run(
            [sys.executable, str(script), "--one", item["id"]],
            cwd=str(cwd), env=env, capture_output=True, text=True, timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return {"id": item["id"], "answer": "", "error": f"timeout after {timeout}s", "seconds": timeout}
    payload = None
    for line in (proc.stdout or "").splitlines():
        if line.startswith(MARK):
            try:
                payload = json.loads(line[len(MARK):])
            except ValueError:
                payload = None
    if payload is None:
        detail = ((proc.stderr or "") + (proc.stdout or "")).strip()[-300:]
        return {"id": item["id"], "answer": "", "error": f"runner failed (exit {proc.returncode}): {detail}",
                "seconds": round(time.time() - started, 2)}
    return payload


def _head():
    try:
        from agent import snapshots

        return snapshots.head()
    except Exception:
        return ""


def _previous(history):
    """The last saved run, if any."""
    try:
        lines = [line for line in history.read_text(encoding="utf-8").splitlines() if line.strip()]
        return json.loads(lines[-1]) if lines else None
    except (OSError, ValueError):
        return None


def _ok_map(record):
    if not record:
        return {}
    rows = record.get("results")
    if rows:
        return {row["id"]: bool(row.get("ok")) for row in rows}
    failed = set(record.get("failed") or [])
    return {tid: tid not in failed for tid in record.get("ids") or []}


def summarize(results, elapsed):
    total = len(results)
    passed = sum(1 for row in results if row["ok"])
    score = round(100.0 * passed / total, 1) if total else 0.0
    categories = {}
    for row in results:
        bucket = categories.setdefault(row["category"], {"passed": 0, "total": 0})
        bucket["total"] += 1
        bucket["passed"] += int(row["ok"])
    return {
        "at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "commit": _head(),
        "total": total,
        "passed": passed,
        "score": score,
        "seconds": round(elapsed, 1),
        "categories": categories,
        "failed": [row["id"] for row in results if not row["ok"]],
        "ids": [row["id"] for row in results],
        "results": results,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Eval harness for Firebull Agent.")
    parser.add_argument("--list", action="store_true", help="Show the task list and exit.")
    parser.add_argument("--limit", type=int, default=0, help="Run only the first N tasks.")
    parser.add_argument("--category", default="", help="Run one category only.")
    parser.add_argument("--id", default="", help="Run one task by id, or a comma list of ids.")
    parser.add_argument("--fixed", action="store_true", help="Run the small fixed subset of tasks.")
    parser.add_argument("--strict", action="store_true", help="Exit 1 on a regression or below --min-pass.")
    parser.add_argument("--min-pass", type=float, default=0.0, help="Minimum score percent for --strict.")
    parser.add_argument("--fake", action="store_true", help="Offline self-test with canned answers.")
    parser.add_argument("--in-place", action="store_true", help="Run in this workspace instead of a temp copy.")
    parser.add_argument("--one", default="", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    tasks = load_tasks()
    if args.one:
        item = next((row for row in tasks if row.get("id") == args.one), None)
        if item is None:
            print(MARK + json.dumps({"id": args.one, "answer": "", "error": "unknown task id", "seconds": 0}))
            return 2
        result = run_one(item)
        print(MARK + json.dumps(result, ensure_ascii=False))
        return 0

    wanted_ids = [part.strip() for part in args.id.split(",") if part.strip()]
    if args.fixed:
        wanted_ids = FIXED_IDS
    selected = [
        item for item in tasks
        if (not args.category or item.get("category") == args.category)
        and (not wanted_ids or item.get("id") in wanted_ids)
    ]
    if args.limit and args.limit > 0:
        selected = selected[:args.limit]

    if args.list:
        for item in selected:
            print(f"{item.get('category', '?'):7} {item.get('id', '?'):26} {item['task']}")
        print(f"\n{len(selected)} task(s) in {TASKS_FILE}")
        return 0

    if not selected:
        print("No task matches that filter.")
        return 2

    if args.fake:
        os.environ["EVAL_FAKE"] = "1"
    else:
        from agent.env import load_env

        load_env()

    history = history_path()
    previous = _previous(history)
    prev_ok = _ok_map(previous)
    started = time.time()

    tmp = None
    if args.in_place:
        copy = ROOT
    else:
        tmp, copy = make_workcopy()
    script = Path(copy) / "scripts" / "benchmark.py"

    results = []
    try:
        for index, item in enumerate(selected, 1):
            raw = run_task(item, script, copy)
            ok, reason = judge(raw.get("answer", ""), item)
            if raw.get("error"):
                ok = False
                reason = (reason + "; " if reason else "") + raw["error"]
            row = {
                "id": item["id"],
                "category": item.get("category", "other"),
                "task": item["task"][:120],
                "ok": bool(ok),
                "seconds": raw.get("seconds", 0),
                "reason": "" if ok else str(reason)[:240],
                "answer": (raw.get("answer") or "")[:240],
            }
            results.append(row)
            tag = "PASS" if ok else "FAIL"
            print(f"{tag} {row['seconds']:5.1f}s {row['category']:7} {row['id']:26} {row['task'][:60]}")
            if not ok:
                print(f"     reason: {row['reason']}")
                if row["answer"]:
                    print(f"     answer: {row['answer'][:160]!r}")
    finally:
        if tmp is not None:
            shutil.rmtree(tmp, ignore_errors=True)

    record = summarize(results, time.time() - started)
    history.parent.mkdir(parents=True, exist_ok=True)
    with history.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    now_ok = {row["id"]: row["ok"] for row in results}
    common = [tid for tid in now_ok if tid in prev_ok]
    regressed = [tid for tid in common if prev_ok[tid] and not now_ok[tid]]
    fixed = [tid for tid in common if not prev_ok[tid] and now_ok[tid]]
    delta = None
    if previous:
        delta = round(record["score"] - float(previous.get("score", 0.0)), 1)

    latest = {"record": record, "previous_at": (previous or {}).get("at"),
              "delta": delta, "regressed": regressed, "fixed": fixed}
    latest_path().write_text(json.dumps(latest, ensure_ascii=False, indent=1), encoding="utf-8")

    print()
    line = f"SCORE {record['passed']}/{record['total']} ({record['score']}%)"
    if delta is None:
        line += "  (first run, saved as baseline)"
    else:
        sign = "+" if delta > 0 else ""
        line += f"  {sign}{delta} vs last run ({previous.get('score')}%)"
    print(line)
    print("By category: " + " | ".join(
        f"{name} {bucket['passed']}/{bucket['total']} ({round(100.0 * bucket['passed'] / bucket['total'])}%)"
        for name, bucket in sorted(record["categories"].items())
    ))
    if regressed:
        print("Regressed (passed before, failed now): " + ", ".join(regressed))
    if fixed:
        print("Fixed (failed before, passed now): " + ", ".join(fixed))
    print(f"Saved to {history} and {latest_path()}")

    if args.strict and (regressed or record["score"] < args.min_pass):
        print("STRICT: regression or score below minimum -> exit 1")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
