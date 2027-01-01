#!/usr/bin/env python3
"""Telegram bot front end.

Flow:
1. Every owner message gets an instant answer from agent/manager.py. No model call.
2. Free chat is upgraded in the background by agent/chat.py (the message is edited).
3. Real work runs as background jobs (agent/jobs.py). Jobs push their own progress,
   screenshots and final result to this chat through agent/notify.py.

Env: TELEGRAM_BOT_TOKEN (required), TELEGRAM_CHAT_ID (the only chat it answers).
Run: python scripts/tgbot.py
"""
import json
import os
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent import chat, jobs, manager, media, notify, registry, scheduler, snapshots
from agent.env import load_env, reload_env
from agent.telegram import Telegram
from agent.text import clip, first_line, plain, took
from agent.paths import WS


from agent import approval_buttons  # noqa: E402


def log(line):
    print(f"{time.strftime('%H:%M:%S')} {line}", flush=True)


_CHAT_LOCKS = {}
_CHAT_LOCKS_GUARD = threading.Lock()


def _chat_lock(chat_id):
    """One message at a time per chat: a voice note and the next text keep their order."""
    with _CHAT_LOCKS_GUARD:
        lock = _CHAT_LOCKS.get(chat_id)
        if lock is None:
            lock = threading.RLock()
            _CHAT_LOCKS[chat_id] = lock
        return lock


def send_job_result(bot, job, chat_id):
    """Final answer of a finished job, in the agent's own words. No log dump."""
    if job["status"] == "done":
        text = plain(job.get("result")) or "Kaam pura hua, par jawab khali aaya."
    elif job["status"] == "cancelled":
        text = "Kaam band kar diya bhai."
    else:
        reason = first_line(plain(job.get("error")), 400) or "wajah pata nahi chali."
        text = f"Kaam fail ho gaya: {reason}"
    bot.send_text(chat_id, clip(text, 3500))


def reporter(bot, event, job, line=""):
    """Called by the job worker. Only real results and pictures reach the chat."""
    chat_id = job.get("chat_id") or notify.chat_id()
    if not chat_id:
        return
    try:
        if event in ("image", "video") and line and Path(line).is_file():
            bot.send_file(chat_id, line)
        elif event in ("done", "cancelled", "error"):
            send_job_result(bot, job, chat_id)
    except Exception as error:
        log(f"[progress] {error}")


def typing_loop(bot, chat_id, done):
    """Keep the typing sign on while the model writes. Shows life, no fixed text."""
    while not done.wait(4):
        try:
            bot.typing(chat_id)
        except Exception:
            return


def fallback(reply):
    """One honest line when the model cannot answer at all."""
    return "Bhai, abhi model se baat nahi ban rahi. Ek minute baad phir bolo."


class Bubble:
    """One chat bubble that grows while the model writes. One edit per second."""

    def __init__(self, bot, chat_id):
        self.bot = bot
        self.chat_id = chat_id
        self.message_id = None
        self.text = ""
        self.started = time.time()
        self.edited = 0.0
        self.lock = threading.Lock()

    def show(self, partial):
        """Take the growing answer and keep the bubble up to date."""
        body = clip(plain(partial), 3900)
        if not body:
            return
        with self.lock:
            now = time.time()
            try:
                if self.message_id is None:
                    if len(body) < 12 and now - self.started < 0.9:
                        return
                    ids = self.bot.send_text(self.chat_id, body)
                    self.message_id = ids[0] if ids else None
                elif now - self.edited >= 1.0 and body != self.text:
                    self.bot.edit_text(self.chat_id, self.message_id, body)
                else:
                    return
            except Exception as error:
                log(f"[bubble] {error}")
                return
            self.text = body
            self.edited = now

    def finish(self, answer):
        """Put the final answer in the bubble, or make one when there is none."""
        body = clip(plain(answer), 3900)
        with self.lock:
            if not body:
                return self.text
            for attempt in range(2):
                try:
                    if self.message_id is None:
                        ids = self.bot.send_text(self.chat_id, body)
                        self.message_id = ids[0] if ids else None
                        self.text = body
                        return body
                    if body != self.text:
                        self.bot.edit_text(self.chat_id, self.message_id, body)
                        self.text = body
                    return body
                except Exception as error:
                    log(f"[bubble] {error}")
                    time.sleep(1.5)
                    if attempt == 1:
                        # The edit keeps failing: send the answer as a new message so it never vanishes.
                        try:
                            self.bot.send_text(self.chat_id, body)
                        except Exception as again:
                            log(f"[bubble] {again}")
        return body or self.text


PENDING_APPROVALS = WS / "pending_job_approvals.json"


def _load_pending():
    if not PENDING_APPROVALS.exists():
        return []
    try:
        data = json.loads(PENDING_APPROVALS.read_text())
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def _save_pending(rows):
    try:
        PENDING_APPROVALS.parent.mkdir(parents=True, exist_ok=True)
        PENDING_APPROVALS.write_text(json.dumps(rows, ensure_ascii=False, indent=1))
    except OSError:
        pass


def _is_risky_text(text):
    low = (text or "").lower()
    markers = ("shell", "rm ", "chmod", "chown", "self_edit", "self edit", "write_file",
               "file write", "delete", "install", "kill", "restart", "apt ", "pip install",
               "code change", "modify code", "browser submit", "submit")
    return any(marker in low for marker in markers)


def handle(bot, chat_id, text, max_steps):
    """Answer one owner message. Every word comes from the model, never a canned list."""
    with _chat_lock(chat_id):
        return _handle(bot, chat_id, text, max_steps)


def _handle(bot, chat_id, text, max_steps):
    log(f"[msg] {chat_id}: {text[:80]}")
    # Member safety is enforced at tool time in agent.policy (fail closed), not by
    # guessing from the request text.
    hint = ""
    try:
        hint = manager.handle(text, chat_id, max_steps=max_steps).hint
    except Exception as error:
        log(f"[manager] {error}")

    done = threading.Event()
    threading.Thread(target=typing_loop, args=(bot, chat_id, done), daemon=True).start()
    bubble = Bubble(bot, chat_id)
    started = time.time()
    try:
        answer = chat.reply(text, on_text=bubble.show, hint=hint)
    except Exception as error:
        log(f"[chat] {error}")
        answer = ""
    finally:
        done.set()

    failed = False
    if not answer and bubble.message_id is None:
        answer = fallback(None)
        failed = True
        log("[chat] no model answer, sent one short line")
    shown = bubble.finish(answer)
    if not failed:
        chat.record(text, shown)
    log(f"[sent] {took(time.time() - started)} · {first_line(shown, 110)}")
    return shown


def voice_item(message):
    """The voice note, audio or video attachment of an owner message, if any."""
    if message.get("voice"):
        return message["voice"], ".ogg"
    if message.get("audio"):
        return message["audio"], Path(message["audio"].get("file_name") or "audio.mp3").suffix or ".mp3"
    if message.get("video_note"):
        return message["video_note"], ".mp4"
    doc = message.get("document") or {}
    mime = (doc.get("mime_type") or "").lower()
    if doc.get("file_id") and (mime.startswith("audio/") or mime.startswith("video/")):
        return doc, Path(doc.get("file_name") or "media.bin").suffix or ".bin"
    return None, ""


def image_item(message):
    """The picture of an owner message: a photo, or an image sent as a file."""
    photos = message.get("photo") or []
    if photos:
        best = max(
            photos,
            key=lambda row: (row.get("width") or 0) * (row.get("height") or 0) or row.get("file_size") or 0,
        )
        return best, ".jpg"
    doc = message.get("document") or {}
    mime = (doc.get("mime_type") or "").lower()
    name = Path(doc.get("file_name") or "")
    if doc.get("file_id") and (mime.startswith("image/") or name.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp")):
        return doc, name.suffix.lower() or ".png"
    return None, ""


def handle_image(bot, chat_id, message, max_steps):
    """Look at an owner picture (vision model), then answer it like a text message."""
    with _chat_lock(chat_id):
        _handle_image(bot, chat_id, message, max_steps)


def _handle_image(bot, chat_id, message, max_steps):
    item, suffix = image_item(message)
    if not item:
        return
    target = Path(__file__).resolve().parent.parent / "workspace" / "uploads" / (
        f"incoming_{message.get('message_id') or int(time.time())}{suffix}"
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    log(f"[image] {chat_id}: downloading {suffix}")
    caption = owner_text(message)
    try:
        bot.download_file(item["file_id"], str(target))
        from agent import vision

        seen = vision.describe(str(target), caption)
        if seen.get("ok"):
            body = (
                f"Vision model ({seen.get('model')}) ne image dekhi aur bataya:\n"
                + str(seen.get("description") or "")[:2500]
            )
            log(f"[image] {chat_id}: seen by {seen.get('model')}")
        else:
            body = "Image dekhi nahi ja saki. Reason: " + str(seen.get("error") or "unknown")[:200]
            log(f"[image] {chat_id}: vision failed: {str(seen.get('error'))[:160]}")
    except Exception as error:
        log(f"[image] {error}")
        body = "Image download nahi hui. Reason: " + str(error)[:160]
    head = "[Owner ne image bheji. File: " + str(target)
    if caption:
        head += " | Caption: " + caption
    head += "]\n"
    handle(bot, chat_id, head + body, max_steps)


def handle_voice(bot, chat_id, message, max_steps):
    """Transcribe an owner voice note or audio file, then answer it like a text message."""
    with _chat_lock(chat_id):
        _handle_voice(bot, chat_id, message, max_steps)


def _handle_voice(bot, chat_id, message, max_steps):
    item, suffix = voice_item(message)
    if not item:
        return
    target = Path(__file__).resolve().parent.parent / "workspace" / "media" / (
        f"incoming_{message.get('message_id') or int(time.time())}{suffix}"
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    log(f"[voice] {chat_id}: downloading {suffix}")
    try:
        bot.download_file(item["file_id"], str(target))
        heard = media.transcribe(str(target))
    except Exception as error:
        log(f"[voice] {error}")
        heard = {"ok": False, "error": str(error)}
    finally:
        target.unlink(missing_ok=True)
    text = (heard.get("text") or "").strip()
    if text:
        note = "[Owner ka voice note, transcribe kiya:]\n" + text
    else:
        note = (
            "[Owner ne voice note ya audio bheja, par usme saaf baat nahi mili. Reason: "
            + str(heard.get("error") or "no speech found")[:160]
            + "]"
        )
    shown = handle(bot, chat_id, note, max_steps)
    # Voice in -> voice out: send the answer as a voice note too.
    try:
        from agent import tts

        audio = tts.speak(shown or note)
        if audio:
            bot.send_voice(chat_id, str(audio))
    except Exception as error:
        log(f"[tts] {error}")


def next_offset(bot):
    """Skip messages that waited while the bot was off."""
    try:
        updates = bot.call("getUpdates", {"offset": -1}) or []
    except Exception:
        return 0
    return updates[-1]["update_id"] + 1 if updates else 0


def owner_text(message):
    """Text of a Telegram message, including captions on pictures."""
    return (message.get("text") or message.get("caption") or "").strip()


def _warm_models():
    """Fetch the model list and probe the best models at start, so the first job is fast."""
    try:
        from agent import models
        from agent.llm import LLM

        for row in LLM().providers:
            models.list_models(row["base_url"], row["api_key"], timeout=8)
            if not models.picked(row["base_url"]):
                models.pick(row["base_url"], row["api_key"])
    except Exception:
        pass


def self_review_loop(bot, chat_id):
    """Review the code every so often; tell the owner about real errors.

    It never changes code by itself. A fix needs the owner's yes (self_edit).
    SELF_REVIEW_MINUTES sets the gap (default 360 = 6 hours).
    """
    try:
        gap = max(1, int(os.environ.get("SELF_REVIEW_MINUTES") or 360)) * 60
    except ValueError:
        gap = 360 * 60
    from agent.tools import review
    while True:
        time.sleep(gap)
        try:
            report = review.scan()
            review.save_report(report)
            log(f"[review] {report['count']} issue(s)")
            if not report["ok"] and chat_id:
                text = ("Code review me ye mila:\n" + "\n".join(report["lines"][:6])
                        + "\n\nBatao to main ye theek karoon? Haan bolo to approval ke baad code change karunga.")
                bot.send_text(chat_id, clip(text, 3000))
        except Exception as error:
            log(f"[review] {error}")


def main():
    load_env()
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    from agent import roles

    allowed_owner = roles.owner_chat_id()
    allowed = allowed_owner
    max_steps = int(os.environ.get("TELEGRAM_MAX_STEPS") or 0)
    if not token:
        sys.exit("TELEGRAM_BOT_TOKEN is empty. Put it in .env.")

    bot = Telegram(token)
    notify.configure(bot, allowed_owner)
    snapshots.init()
    for name, error in registry.boot().items():
        log(f"[warn] {name} failed to load:\n{error}")
    jobs.recover(resume=False)  # old unfinished work is closed, never restarted by itself
    jobs.set_reporter(lambda event, job, line="": reporter(bot, event, job, line))
    media.cleanup(max_age=0)
    scheduler.start_background()
    threading.Thread(target=_warm_models, daemon=True, name="warm-models").start()
    threading.Thread(target=self_review_loop, args=(bot, allowed), daemon=True, name="self-review").start()
    log(f"Bot started. Manager ready. Workers: {jobs.workers()}. Allowed chats: {', '.join(r['chat_id'] for r in roles.allowed()) or 'not set yet'}")

    offset = next_offset(bot)
    while True:
        try:
            updates = bot.call("getUpdates", {"offset": offset, "timeout": 25}, timeout=40) or []
        except Exception as error:
            log(f"[poll] {error}")
            time.sleep(3)
            continue

        # Pick up keys or settings added to .env while the bot runs (like a DeepSeek key).
        changed = reload_env()
        if changed:
            log("[env] reloaded: " + ", ".join(changed))
        media.cleanup()

        for update in updates:
            offset = update["update_id"] + 1
            if update.get("callback_query"):
                approval_buttons.press(bot, update["callback_query"], allowed, jobs)
                continue
            message = update.get("message") or {}
            text = owner_text(message)
            chat_id = str((message.get("chat") or {}).get("id", ""))
            if not chat_id:
                continue
            from agent import roles as _roles
            if not _roles.is_allowed(chat_id):
                if not _roles.allowed():
                    log(f"[setup] message from chat id {chat_id}. Put that id in TELEGRAM_CHAT_ID or TELEGRAM_ALLOWED_CHATS.")
                else:
                    log(f"[skip] chat id {chat_id} not allowed.")
                continue
            # Owner approval for member risky jobs.
            from agent import roles as _roles2
            if _roles2.is_owner(chat_id) and text.lower().startswith(("approve ", "deny ")):
                parts = text.split()
                if len(parts) >= 2 and parts[1].isdigit():
                    req_id = int(parts[1])
                    pending = _load_pending()
                    req = next((r for r in pending if r.get("id") == req_id), None)
                    if req and req.get("status") == "pending":
                        if text.lower().startswith("approve"):
                            req["status"] = "approved"
                            _save_pending(pending)
                            meta = jobs.start(req.get("task", ""), chat_id=req.get("chat_id", ""), max_steps=req.get("max_steps") or 0)
                            bot.send_text(chat_id, f"Approved. Job {meta['id'] if meta else ''} started.")
                            try:
                                bot.send_text(req.get("chat_id", ""), "Owner ne approval de di. Kaam shuru.")
                            except Exception:
                                pass
                        else:
                            req["status"] = "denied"
                            _save_pending(pending)
                            bot.send_text(chat_id, f"Denied request {req_id}.")
                            try:
                                bot.send_text(req.get("chat_id", ""), "Owner ne approval nahi di. Kaam nahi hoga.")
                            except Exception:
                                pass
                        continue
            item, _suffix = image_item(message)
            if item:
                log(f"[image] {chat_id}: queued")
                threading.Thread(target=handle_image, args=(bot, chat_id, message, max_steps), daemon=True).start()
                continue
            item, _suffix = voice_item(message)
            if item:
                threading.Thread(target=handle_voice, args=(bot, chat_id, message, max_steps), daemon=True).start()
                continue
            if not text:
                bot.send_text(chat_id, "Text, voice note, ya photo bhejo bhai.")
                continue
            threading.Thread(target=handle, args=(bot, chat_id, text, max_steps), daemon=True).start()


if __name__ == "__main__":
    main()
