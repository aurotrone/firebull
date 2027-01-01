"""Offline tests for channels, remote, plan, plugins. Run: python tests/new_features.py"""
import hashlib, hmac, json, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from agent import channels, jobs, policy, registry

registry.load_tools()
assert not registry.LOAD_ERRORS, registry.LOAD_ERRORS
from agent.tools import connect

os.environ.update(WHATSAPP_APP_SECRET="s", WHATSAPP_OWNER="91", DISCORD_OWNER_ID="me", DISCORD_CHANNEL_ID="c")
raw = json.dumps({"entry": [{"changes": [{"value": {"messages": [
    {"from": "91", "type": "text", "text": {"body": "hi"}},
    {"from": "99", "type": "text", "text": {"body": "evil"}}]}}]}]}).encode()
good = "sha256=" + hmac.new(b"s", raw, hashlib.sha256).hexdigest()
assert channels.whatsapp_texts(raw, good) == ["hi"]
assert channels.whatsapp_texts(raw, "sha256=bad") == []

channels._http = lambda url, headers, body=None: [{"id": "5", "content": "a", "author": {"id": "me"}},
                                                   {"id": "6", "content": "b", "author": {"id": "other"}}]
client = channels.Discord(); client.last = "1"
assert client.poll() == ["a"] and client.last == "6"

sent, notes, started = [], [], []
class Client:
    def send_text(self, chat, text): sent.append(text)
jobs.waiting = lambda: [{"id": 3}]
jobs.note = lambda i, t: notes.append(t) or True
jobs.start = lambda t, chat_id="": started.append(t) or {"id": 4}
assert channels.handle(Client(), "haan", {3}) == 3 and notes == ["haan"] and not started
assert channels.handle(Client(), "naya kaam", set()) == 4 and started == ["naya kaam"]

assert policy.risk("remote", {"action": "run"}) and policy.risk("peer", {"action": "send"})
assert policy.risk("video_generate", {})
connect._load = lambda name: {"bad": "-oProxyCommand=x"}
assert connect.remote({"action": "run", "machine": "bad", "command": "ls"})["ok"] is False

registry.call = lambda name, args: json.dumps({"ok": args.get("n") != 2})
out = connect.browser_plan({"steps": [{"n": 1}, {"n": 2}, {"n": 3}]})
assert out["ok"] is False and len(out["done"]) == 2
assert connect.browser_plan({"steps": [{}] * 17})["ok"] is False
print("new features: all checks passed")

from agent import loop
from agent.llm import LLMError
loop.time.sleep = lambda s: None
class Flaky:
    n = 0
    def chat(self, m, t):
        self.n += 1
        if self.n < 3:
            e = LLMError("down"); e.kind = "net"; raise e
        return "ok"
assert loop._chat_retry(Flaky(), [], [], lambda line: None) == "ok"
assert f"{len(registry.TOOLS)} tools in total" in loop.system_prompt(None)
print("retry and tool count: passed")
