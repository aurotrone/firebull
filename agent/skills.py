"""Skills: short how-to notes the agent writes for itself.

One markdown file per skill in workspace/skills/. The loop shows the index,
so the agent sees its own hard-won tricks on every run.
"""
import re

from agent.paths import WS

DIR = WS / "skills"
PENDING_DIR = WS / "skills_pending"


def _slug(name):
    slug = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")
    return slug or "skill"


def result_path(name):
    return DIR / f"{_slug(name)}.md"


def save(name, body):
    """Create or replace a skill: first line is the short description."""
    DIR.mkdir(parents=True, exist_ok=True)
    path = result_path(name)
    text = (body or "").strip()
    if not text.startswith("#"):
        text = f"# {name}\n\n{text}"
    path.write_text(text + "\n", encoding="utf-8")
    return path


def names():
    if not DIR.exists():
        return []
    return sorted(path.stem for path in DIR.glob("*.md"))


def read(name):
    for path in (result_path(name), DIR / f"{name}.md"):
        if path.exists():
            return path.read_text(errors="replace")
    return ""


def index(limit=12):
    """One line per skill: name and its first text line."""
    lines = []
    for name in names()[:limit]:
        body = [line.strip() for line in read(name).splitlines() if line.strip()]
        summary = body[1] if len(body) > 1 else ""
        lines.append(f"- {name}: {summary[:100]}")
    return "\n".join(lines)


def _slug2(name):
    return _slug(name)


def save_pending(name, body):
    """Save an auto-generated skill for owner approval. Not loaded until approved."""
    PENDING_DIR.mkdir(parents=True, exist_ok=True)
    path = PENDING_DIR / f"{_slug(name)}.md"
    text = (body or "").strip()
    if not text.startswith("#"):
        text = f"# {name}\n\n{text}"
    path.write_text(text + "\n", encoding="utf-8")
    return path


def pending_names():
    if not PENDING_DIR.exists():
        return []
    return sorted(path.stem for path in PENDING_DIR.glob("*.md"))


def read_pending(name):
    path = PENDING_DIR / f"{_slug(name)}.md"
    if path.exists():
        return path.read_text(errors="replace")
    for p in PENDING_DIR.glob("*.md"):
        if p.stem == name:
            return p.read_text(errors="replace")
    return ""


def approve_skill(name):
    body = read_pending(name)
    if not body:
        return {"ok": False, "error": "No pending skill with that name."}
    path = save(name, body)
    try:
        (PENDING_DIR / f"{_slug(name)}.md").unlink(missing_ok=True)
    except Exception:
        pass
    return {"ok": True, "name": name, "path": str(path)}


def reject_skill(name):
    try:
        (PENDING_DIR / f"{_slug(name)}.md").unlink(missing_ok=True)
        return {"ok": True, "removed": name}
    except Exception as error:
        return {"ok": False, "error": str(error)}
