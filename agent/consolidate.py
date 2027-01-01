"""Memory consolidation.

Weekly-ish job:
- Back up facts before any cleanup.
- Read old job transcripts (cards) and turn them into a real summary fact.
- Merge duplicate facts.
- Archive low-value old facts (importance <= 2 and older than 90 days).
"""
import json
import time

from agent import memory
from agent.paths import WS

ARCHIVE = WS / "memory" / "archive.jsonl"


def _backup():
    try:
        memory.DIR.mkdir(parents=True, exist_ok=True)
        if not memory.FACTS.exists():
            return
        stamp = time.strftime("%Y%m%d_%H%M%S")
        target = memory.DIR / f"facts.backup.{stamp}.jsonl"
        target.write_text(memory.FACTS.read_text(encoding="utf-8"), encoding="utf-8")
    except Exception:
        pass


def _merge_duplicates():
    rows = memory._rows(memory.FACTS) if hasattr(memory, "_rows") else []
    seen = set()
    kept = []
    for row in rows:
        text = (row.get("text") or "").strip().lower()
        if text in seen:
            continue
        seen.add(text)
        kept.append(row)
    if len(kept) == len(rows):
        return 0
    memory.DIR.mkdir(parents=True, exist_ok=True)
    memory.FACTS.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in kept) + ("\n" if kept else ""),
        encoding="utf-8",
    )
    return len(rows) - len(kept)


def _archive_old(days=90):
    cutoff = time.time() - days * 86400
    rows = memory._rows(memory.FACTS)
    keep = []
    archived = []
    for row in rows:
        if (row.get("importance", 3) or 3) <= 2 and float(row.get("at", time.time())) < cutoff:
            archived.append(row)
        else:
            keep.append(row)
    if not archived:
        return 0
    ARCHIVE.parent.mkdir(parents=True, exist_ok=True)
    with ARCHIVE.open("a", encoding="utf-8") as handle:
        for row in archived:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    memory.FACTS.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in keep) + ("\n" if keep else ""),
        encoding="utf-8",
    )
    return len(archived)


def _summarize_jobs():
    try:
        cards = memory.cards(50)
    except Exception:
        cards = []
    if not cards:
        return 0
    lines = []
    for card in cards:
        task = (card.get("task") or "").strip()
        status = card.get("status") or ""
        result = (card.get("result") or "").strip()
        if not task:
            continue
        entry = f"{task}"
        if result:
            entry += f" -> {result}"
        entry += f" ({status})"
        lines.append(entry)
    if not lines:
        return 0
    text_block = "\n".join(lines)
    summary = ""
    try:
        from agent.llm import LLM

        llm = LLM()
        message = llm.chat([
            {"role": "system", "content": "Summarize these job records into one short plain sentence. No markdown."},
            {"role": "user", "content": text_block},
        ])
        summary = (message.get("content") or "").strip()
    except Exception:
        summary = ""
    if not summary:
        summary = "Recent work summary: " + " | ".join(lines)
    try:
        memory.remember(summary, tag="job-summary", importance=3)
        return 1
    except Exception:
        return 0


def run():
    _backup()
    merged = _merge_duplicates()
    archived = _archive_old()
    summarized = _summarize_jobs()
    return {"ok": True, "merged": merged, "archived": archived, "summarized": summarized}