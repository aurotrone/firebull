"""End-to-end check of the bot flow with a fake Telegram client and the real model."""
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from agent.env import load_env

load_env()
from agent import chat, jobs, notify
from scripts import tgbot


class FakeBot:
    def __init__(self):
        self.sent = []
        self.files = []

    def send_text(self, chat_id, text):
        self.sent.append(text)
        return [len(self.sent)]

    def edit_text(self, chat_id, message_id, text):
        self.sent.append(text)

    def send_file(self, chat_id, path, caption="", as_document=False):
        self.files.append(str(path))
        return {}

    def typing(self, chat_id):
        return True

    def call(self, method, params=None, files=None, timeout=None):
        return True

    def download_file(self, file_id, dest):
        shutil.copyfile(file_id, dest)
        return dest


def run():
    chat.HISTORY = Path(tempfile.mkdtemp()) / "chat.json"
    # Work-hint check only: no real background job is queued by this test.
    jobs.start = lambda task, chat_id="", max_steps=0: {"id": 999, "status": "queued", "task": task}
    bot = FakeBot()
    notify.configure(bot, "test")
    results = {}

    def ask(name, fn):
        bot.sent.clear()
        t0 = time.time()
        fn()
        results[name] = (round(time.time() - t0, 2), bot.sent[-1] if bot.sent else "")
        print(f"[{name}] {results[name][0]}s :: {results[name][1][:220]}")

    ask("text-self-files", lambda: tgbot.handle(bot, "test", "Tumhare ander kitni files h bahi.", 0))
    ask("text-talk", lambda: tgbot.handle(bot, "test", "Tum btao", 0))
    ask("text-work-hint", lambda: tgbot.handle(bot, "test", "example.com kholo aur title batao", 0))

    photo = ROOT / "workspace" / "uploads" / "incoming_224.jpg"
    if photo.is_file():
        message = {"message_id": 901, "chat": {"id": "test"}, "photo": [{"file_id": str(photo), "width": 720, "height": 1600}]}
        ask("photo", lambda: tgbot.handle_image(bot, "test", message, 0))

    speech = ROOT / "workspace" / "media" / "speech.wav"
    if speech.is_file():
        message = {"message_id": 902, "chat": {"id": "test"}, "document": {"file_id": str(speech), "mime_type": "audio/wav", "file_name": "speech.wav"}}
        ask("voice", lambda: tgbot.handle_voice(bot, "test", message, 0))

    assert results["text-self-files"][1] and "language model" not in results["text-self-files"][1].lower()
    assert any(ch.isdigit() for ch in results["text-self-files"][1]), results["text-self-files"]
    assert results["text-talk"][1]
    assert results["text-work-hint"][1]
    if "photo" in results:
        assert results["photo"][1] and "download nahi" not in results["photo"][1].lower()
    if "voice" in results:
        assert results["voice"][1] and "saaf baat nahi" not in results["voice"][1].lower()
    print("fake telegram e2e: all passed")


if __name__ == "__main__":
    run()
