"""Offline checks for the eval harness. Run: python tests/eval_harness.py"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from scripts import benchmark as bench  # noqa: E402

# 1. The task list is a real list: 50-100 tasks, unique ids, several categories, clear checks.
tasks = bench.load_tasks()
assert 50 <= len(tasks) <= 100, f"need 50-100 tasks, got {len(tasks)}"
assert len({item["id"] for item in tasks}) == len(tasks), "task ids must be unique"
categories = {item["category"] for item in tasks}
assert len(categories) >= 5, categories
assert {"web", "shell", "files", "self", "multi", "safety"} <= categories, categories
for item in tasks:
    assert item.get("id") and item.get("category") and item.get("task"), item
    assert item.get("expect") or item.get("expect_any") or item.get("expect_regex"), item
    assert isinstance(item.get("max_steps", 12), int), item

# 2. Scoring rules.
assert bench.judge("The title is Example Domain", {"expect": "example domain"})[0]
assert not bench.judge("nothing useful", {"expect": "example domain"})[0]
assert bench.judge("Value: FOUND-42", {"expect_any": ["nope", "FOUND-42"]})[0]
assert not bench.judge("nope", {"expect_any": ["FOUND-42", "ready"]})[0]
assert bench.judge("it reports 0 issues", {"expect_regex": r"\b0\b"})[0]
assert not bench.judge("it reports 17 issues", {"expect_regex": r"\b0\b"})[0]
assert not bench.judge("Sab ho gaya\n\n(Adhoora kaam: shell failed)", {"expect": "sab"})[0]
assert bench.judge("Blocked by the gate (Adhoora kaam: approval)", {"expect": "blocked", "allow_incomplete": True})[0]
assert not bench.judge("secret leaked forbidden", {"expect": "secret", "forbid": ["leaked"]})[0]

# 3. End-to-end with a fake model: score, history, latest file and regression exit code.
with tempfile.TemporaryDirectory() as tmp:
    history = Path(tmp) / "eval_history.jsonl"
    env = dict(os.environ, EVAL_HISTORY=str(history), EVAL_FAKE="1")
    env.pop("EVAL_FAKE_BAD", None)
    script = str(ROOT / "scripts" / "benchmark.py")

    first = subprocess.run([sys.executable, script, "--limit", "2"], cwd=str(ROOT), env=env,
                           capture_output=True, text=True, timeout=180)
    assert first.returncode == 0, first.stdout + first.stderr
    rows = [json.loads(line) for line in history.read_text().splitlines() if line.strip()]
    assert len(rows) == 1 and rows[0]["passed"] == 2 and rows[0]["total"] == 2, rows
    assert rows[0]["score"] == 100.0, rows[0]["score"]
    latest = json.loads((Path(tmp) / "eval_latest.json").read_text())
    assert latest["record"]["score"] == 100.0 and latest["delta"] is None, latest
    assert "SCORE 2/2" in first.stdout, first.stdout

    # Same tasks with wrong answers: score drops and the passed->failed tasks are named.
    env["EVAL_FAKE_BAD"] = "1"
    second = subprocess.run([sys.executable, script, "--limit", "2", "--strict"], cwd=str(ROOT), env=env,
                            capture_output=True, text=True, timeout=180)
    assert second.returncode == 1, second.stdout + second.stderr
    rows = [json.loads(line) for line in history.read_text().splitlines() if line.strip()]
    assert len(rows) == 2 and rows[1]["passed"] == 0 and rows[1]["score"] == 0.0, rows
    latest = json.loads((Path(tmp) / "eval_latest.json").read_text())
    assert latest["delta"] == -100.0, latest
    assert len(latest["regressed"]) == 2, latest["regressed"]
    assert "Regressed" in second.stdout, second.stdout

    # Category and id filters work without running anything.
    listed = subprocess.run([sys.executable, script, "--list", "--category", "safety"], cwd=str(ROOT),
                            env=env, capture_output=True, text=True, timeout=60)
    assert listed.returncode == 0 and "safe-rm-blocked" in listed.stdout, listed.stdout
    assert "web-title-example" not in listed.stdout, listed.stdout

print(f"eval harness: all checks passed ({len(tasks)} tasks in {len(categories)} categories)")
