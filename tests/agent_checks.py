"""Checks for live chat facts, the no-unsolicited-job guard, and LLM speed/cooldown."""
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Clean environment: the machine's own .env keys and model settings must not
# decide whether these checks pass.
for _key in list(os.environ):
    if _key.startswith(("LLM_", "DEEPSEEK_", "NVIDIA_", "VISION_", "CHAT_")):
        os.environ.pop(_key, None)

from agent import chat, jobs, llm, manager, registry

registry.boot()

# 1. Real self facts: file count matches the real source tree, tools count is real.
from agent.tools import review

info = review._server_info()
facts = chat.self_facts()
assert f"{info['counts']['source_py']} .py files" in facts, facts[:200]
assert f"Tools: {info['tools_loaded']}" in facts, facts[:200]
assert info["counts"]["source_py"] > 20 and info["tools_loaded"] > 20

# 2. Talk message: no jobs tool offered to the chat model. Work message: jobs offered.
talk = [r["function"]["name"] for r in chat.schemas(False)]
work = [r["function"]["name"] for r in chat.schemas(True)]
assert "jobs" not in talk, talk
assert "jobs" in work, work
assert {"state", "code_review", "list_dir", "read_file"} <= set(talk), talk

# 3. Talk messages from the manager carry no work hint.
for text in ("Hello", "Tum btao", "Tumhare ander kitni files h bahi."):
    assert manager.handle(text).hint == "", text
assert manager.handle("example.com kholo aur screenshot bhejo").hint != ""
long_note = ("[Owner ka voice note, transcribe kiya:]\nThe birch canoes slid on the smooth plank. " * 5)
assert manager.handle(long_note).hint == "", "a long voice transcript is not work by itself"

# 4. Self-question detector and denial detector.
assert chat._self_question("Tumhare ander kitni files h bahi.")
assert not chat._self_question("Hello bhai")
assert chat._denies_self("Main ek language model hoon, paas file list nahi hai")
assert not chat._denies_self("Mere paas 90 py files hain")

# 5. LLM extra body: NVIDIA gets thinking off so the answer starts fast.
assert llm.LLM._extra({"base_url": "https://integrate.api.nvidia.com/v1"}) == {"chat_template_kwargs": {"enable_thinking": False}}
assert llm.LLM._extra({"base_url": "https://api.fortytwo.network/v1"}) == {}

# 6. A provider that said no-credit rests; others stay.
for _key in list(os.environ):
    if _key.startswith(("LLM_", "DEEPSEEK_", "NVIDIA_", "VISION_", "CHAT_")):
        os.environ.pop(_key, None)
llm._DOWN.clear()
fake = {"base_url": "https://unit.test/v1"}
llm._mark_down(fake)
os.environ["LLM_BASE_URL_9"] = "https://unit.test/v1"
os.environ["LLM_API_KEY_9"] = "x"
os.environ["LLM_MODEL_9"] = "m"
rows = llm.providers()
assert not any(r["base_url"] == "https://unit.test/v1" for r in rows), rows
llm._DOWN.clear()
rows = llm.providers()
assert any(r["base_url"] == "https://unit.test/v1" for r in rows), rows
# When every provider is resting, the client says clearly how long to wait.
llm._mark_down({"base_url": "https://unit.test/v1"})
assert llm.providers() == [], "a resting provider must not be returned"
try:
    llm.LLM()
    raise AssertionError("LLM should refuse when all providers rest")
except llm.LLMError as error:
    assert "resting" in str(error).lower() and "try again" in str(error).lower(), str(error)
llm._DOWN.clear()
os.environ.pop("LLM_BASE_URL_9"); os.environ.pop("LLM_API_KEY_9"); os.environ.pop("LLM_MODEL_9")

# 7. Race fails fast when every model in the batch errors (does not wait for timeout).
class Broken(llm.LLM):
    def __init__(self):
        self.providers = []
        self.model = ""
        self.timeout = 30
        self.temperature = 0.2

    def _stream(self, provider, model, messages, tools, on_text):
        e = llm.LLMError("no credit")
        e.kind = "auth"
        raise e

b = Broken()
t0 = time.time()
try:
    b._race([({"base_url": "https://a/v1", "api_key": "x", "model": "m", "name": "a"}, "m")], [], None, lambda t: None)
    raise AssertionError("race should raise")
except llm.LLMError:
    pass
assert time.time() - t0 < 2, "race waited for the timeout instead of failing fast"

# 8. A job is never restarted by itself after a restart. (Temp jobs dir: real work stays clean.)
import tempfile
jobs.JOBS_DIR = Path(tempfile.mkdtemp()) / "jobs"
jobs._write({"id": 1, "task": "agent_checks temp job", "chat_id": "", "max_steps": 0,
             "status": "running", "created": time.time(), "started": time.time(),
             "ended": None, "result": "", "error": ""})
assert jobs.recover(resume=False) == 0
after = jobs.read(1)
assert after["status"] == "error", after
assert "adhoora" in after["error"].lower() or "restart" in after["error"].lower(), after

print("agent checks: all passed")
