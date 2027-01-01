"""Allowed chats and per-chat roles for the Telegram bot.

Sources:
- TELEGRAM_CHAT_ID env: the owner chat (full access).
- TELEGRAM_ALLOWED_CHATS env: comma list of "id" or "id:role" (role: owner/member).
- workspace/allowed_chats.json: list of {chat_id, role, name}.
"""
import json
import os

from agent.paths import WS

STORE = WS / "allowed_chats.json"


def _from_env():
    rows = []
    owner = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if owner:
        rows.append({"chat_id": owner, "role": "owner", "name": "owner"})
    raw = os.environ.get("TELEGRAM_ALLOWED_CHATS", "").strip()
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        if ":" in part:
            cid, role = part.split(":", 1)
        else:
            cid, role = part, "member"
        cid = cid.strip()
        role = (role or "member").strip().lower()
        if cid:
            rows.append({"chat_id": cid, "role": role, "name": role})
    return rows


def _from_file():
    if not STORE.exists():
        return []
    try:
        data = json.loads(STORE.read_text())
        return data if isinstance(data, list) else []
    except (ValueError, OSError):
        return []


def allowed():
    """List of allowed chat records (dedup by chat_id)."""
    out = {}
    for row in _from_env() + _from_file():
        cid = str(row.get("chat_id") or row.get("id") or "").strip()
        if not cid:
            continue
        out[cid] = {"chat_id": cid, "role": str(row.get("role") or "member").lower(),
                    "name": row.get("name") or ""}
    return list(out.values())


def is_allowed(chat_id):
    return any(str(r["chat_id"]) == str(chat_id) for r in allowed())


def role(chat_id):
    for r in allowed():
        if str(r["chat_id"]) == str(chat_id):
            return r["role"]
    return None


def is_owner(chat_id):
    return role(chat_id) == "owner"


def owner_chat_id():
    for r in allowed():
        if r["role"] == "owner":
            return r["chat_id"]
    env = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    return env or (allowed()[0]["chat_id"] if allowed() else "")
