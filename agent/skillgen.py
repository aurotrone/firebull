"""Auto-generate a skill guide after a successful job.

When a job succeeds and seems to have learned a reusable trick (new site,
workaround, tool sequence), a short guide is saved into workspace/skills/ so
the next run can load it. Never raises and never blocks the job.
"""
import threading

from agent import skills
from agent.llm import LLM, LLMError
from agent.text import clip


def _looks_reusable(task, result):
    task = (task or "").lower()
    result = (result or "").lower()
    if len(result) < 80:
        return False
    hints = ("site", "website", "workaround", "captcha", "login", "selector", "url", "trick", "steps")
    return any(h in task or h in result for h in hints)


def generate(task, result, job_id=None):
    """Try to save a skill. Returns the skill name or None."""
    if not _looks_reusable(task, result):
        return None
    try:
        llm = LLM()
    except Exception:
        return None
    prompt = (
        "You are writing a short reusable how-to guide for an agent.\n"
        "Given the task and its successful result, decide if there is a reusable trick "
        "(new site, workaround, selector, sequence). If yes, write a markdown guide with a "
        "# Title line and 3-6 short bullet steps. If no reusable trick, reply with exactly: NO.\n\n"
        f"Task: {clip(task, 400)}\nResult: {clip(result, 800)}\n"
    )
    try:
        message = llm.chat([{"role": "user", "content": prompt}], tools=None)
        content = (message.get("content") or "").strip()
    except LLMError:
        return None
    if not content or content.upper().startswith("NO"):
        return None
    # Pick a slug from first heading or task
    name = None
    for line in content.splitlines():
        if line.strip().startswith("#"):
            name = line.strip().lstrip("#").strip()
            break
    if not name:
        name = (task or "auto-skill")[:40]
    try:
        skills.save_pending(name, content)
        return name
    except Exception:
        return None


def generate_async(task, result, job_id=None):
    def _run():
        try:
            generate(task, result, job_id)
        except Exception:
            pass

    threading.Thread(target=_run, daemon=True).start()
