#!/usr/bin/env python3
"""FireBull Web — a chatgpt-like web UI for the FireBull agent.

Run:  python scripts/webui.py            (default http://127.0.0.1:3220)
Env:  WEBUI_PORT, WEBUI_HOST (127.0.0.1 default), WEBUI_TOKEN (optional)

Endpoints:
  GET  /                  the chat page
  POST /api/chat          {text}            -> starts a job, returns {id}
  GET  /api/job?id=N      job meta + recent log lines + waiting flag
  POST /api/note          {id, text}        -> tell a running job something new
  POST /api/cancel        {id}
  GET  /api/state         agent status: tools, connected apps, queue
  GET  /api/jobs          recent jobs
"""
import json
import os
import secrets
import sys
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent.env import load_env  # noqa: E402

load_env()

from agent import jobs  # noqa: E402

PORT = int(os.environ.get("WEBUI_PORT", "3220"))
HOST = os.environ.get("WEBUI_HOST", "127.0.0.1")
TOKEN = os.environ.get("WEBUI_TOKEN", "").strip()
PASSWORD = os.environ.get("WEBUI_PASSWORD", "").strip() or TOKEN
SESSION_TTL = int(os.environ.get("WEBUI_SESSION_TTL", "86400") or 86400)
SESSIONS = {}  # sid -> expiry timestamp
_LOGIN_ATTEMPTS = {}  # ip -> [timestamps]
_LOGIN_BLOCK = {}


def _needs_token():
    beyond = HOST not in ("127.0.0.1", "localhost", "::1")
    # Password login opens outside access too, not only token.
    if not beyond:
        return False
    return not (TOKEN or PASSWORD)


def _session_ok(handler):
    cookie = handler.headers.get("Cookie") or ""
    sc = SimpleCookie()
    try:
        sc.load(cookie)
    except Exception:
        return False
    morsel = sc.get("firebull_session")
    if not morsel:
        return False
    sid = morsel.value
    expiry = SESSIONS.get(sid)
    if not expiry:
        return False
    if time.time() > expiry:
        SESSIONS.pop(sid, None)
        return False
    return True


def _token_ok(handler, query):
    if not TOKEN and not PASSWORD:
        return True
    given = (handler.headers.get("X-Webui-Token") or "").strip() or (query.get("t") or [""])[0].strip()
    if TOKEN and given == TOKEN:
        return True
    if _session_ok(handler):
        return True
    return False


UI_DIR = Path(__file__).resolve().parent.parent / "ui"


def _ui(name, default=""):
    """Read a file from ui/. The web UI lives in ui/ so it ships as plain files."""
    try:
        return (UI_DIR / name).read_text(encoding="utf-8")
    except OSError:
        return default


PAGE = _ui("index.html", "<h1>FireBull: ui/index.html is missing</h1>")


def _state():
    try:
        from agent import registry

        tools = len(registry.TOOLS)
    except Exception:
        tools = 0
    connected = 0
    try:
        from agent import integrations as I

        connected = sum(1 for r in I.connections() if r.get("status") == "connected")
    except Exception:
        pass
    return {"ok": True, "tools": tools, "connected": connected, "queue": len(jobs.active())}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, code, body, kind="application/json"):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", kind if kind != "application/json" else "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _body(self):
        try:
            length = int(self.headers.get("Content-Length", "0") or 0)
            raw = self.rfile.read(length) if length else b"{}"
            return json.loads(raw.decode() or "{}")
        except Exception:
            return {}

    def do_GET(self):
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        if parsed.path == "/":
            return self._send(200, PAGE, "text/html; charset=utf-8")
        if parsed.path == "/manifest.json":
            return self._send(200, _ui("manifest.json", "{}"), "application/manifest+json")
        if parsed.path == "/sw.js":
            return self._send(200, _ui("sw.js", "self.addEventListener('fetch',()=>{});"), "text/javascript")
        if not _token_ok(self, query):
            return self._send(403, json.dumps({"ok": False, "error": "token needed"}))
        if parsed.path == "/api/state":
            return self._send(200, json.dumps(_state()))
        if parsed.path == "/api/jobs":
            rows = [{"id": m["id"], "task": m.get("task", ""), "status": m.get("status")} for m in jobs.recent(30)]
            return self._send(200, json.dumps({"ok": True, "jobs": rows}))
        if parsed.path == "/api/waiting":
            return self._send(200, json.dumps({"ok": True, "waiting": jobs.waiting()}))
        if parsed.path == "/api/job":
            try:
                job_id = int((query.get("id") or ["0"])[0])
            except ValueError:
                return self._send(400, json.dumps({"ok": False, "error": "bad id"}))
            meta = jobs.read(job_id)
            if not meta:
                return self._send(404, json.dumps({"ok": False, "error": "no such job"}))
            meta = dict(meta)
            meta["log"] = jobs.tail(job_id, 120).splitlines()
            meta["waiting"] = any(w["id"] == job_id for w in jobs.waiting())
            meta["ok"] = True
            return self._send(200, json.dumps(meta))
        return self._send(404, json.dumps({"ok": False, "error": "not found"}))

    def do_POST(self):
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        data = self._body()
        if parsed.path == "/api/login":
            ip = (self.client_address[0] if self.client_address else "") or ""
            now = time.time()
            # rate limit
            if _LOGIN_BLOCK.get(ip, 0) > now:
                return self._send(429, json.dumps({"ok": False, "error": "too many attempts, try later"}))
            pw = (data.get("password") or "").strip()
            if PASSWORD and pw == PASSWORD:
                _LOGIN_ATTEMPTS.pop(ip, None)
                sid = secrets.token_hex(16)
                SESSIONS[sid] = now + SESSION_TTL
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Set-Cookie", f"firebull_session={sid}; Path=/; HttpOnly; SameSite=Lax; Max-Age={SESSION_TTL}")
                self.end_headers()
                self.wfile.write(json.dumps({"ok": True}).encode())
                return
            # failed attempt tracking
            attempts = [t for t in _LOGIN_ATTEMPTS.get(ip, []) if now - t < 300]
            attempts.append(now)
            _LOGIN_ATTEMPTS[ip] = attempts
            if len(attempts) >= 5:
                _LOGIN_BLOCK[ip] = now + 300
            return self._send(403, json.dumps({"ok": False, "error": "bad password"}))
        if not _token_ok(self, query):
            return self._send(403, json.dumps({"ok": False, "error": "token needed"}))
        if parsed.path == "/api/approve":
            try:
                job_id = int(data.get("id") or 0)
            except ValueError:
                return self._send(400, json.dumps({"ok": False, "error": "bad id"}))
            yes = bool(data.get("yes"))
            ok = jobs.note(job_id, "haan" if yes else "nahi")
            return self._send(200 if ok else 409, json.dumps({"ok": ok}))
        if parsed.path == "/api/chat":
            text = (data.get("text") or "").strip()
            if not text:
                return self._send(400, json.dumps({"ok": False, "error": "empty message"}))
            try:
                meta = jobs.start(text, chat_id="web")
            except Exception as error:
                return self._send(500, json.dumps({"ok": False, "error": str(error)[:300]}))
            return self._send(200, json.dumps({"ok": True, "id": meta["id"]}))
        if parsed.path == "/api/note":
            try:
                job_id = int(data.get("id") or 0)
            except ValueError:
                return self._send(400, json.dumps({"ok": False, "error": "bad id"}))
            ok = jobs.note(job_id, data.get("text") or "")
            return self._send(200 if ok else 409, json.dumps({"ok": ok}))
        if parsed.path == "/api/cancel":
            try:
                job_id = int(data.get("id") or 0)
            except ValueError:
                return self._send(400, json.dumps({"ok": False, "error": "bad id"}))
            jobs.cancel(job_id)
            return self._send(200, json.dumps({"ok": True}))
        return self._send(404, json.dumps({"ok": False, "error": "not found"}))


def _warm_models():
    """Warm the model pick in the background, so the first chat message does not wait."""
    try:
        from agent import models
        from agent.llm import LLM

        for row in LLM().providers:
            models.list_models(row["base_url"], row["api_key"], timeout=8)
            if not models.picked(row["base_url"]):
                models.pick(row["base_url"], row["api_key"])
    except Exception:
        pass


def main():
    if _needs_token():
        print("Refusing: WEBUI_HOST is not local and WEBUI_TOKEN is empty. Set a token or bind 127.0.0.1.", file=sys.stderr)
        raise SystemExit(2)
    try:
        jobs.recover()
    except Exception:
        pass
    # Load the tool list now (fast), connect MCP servers in the background so the page is up at once.
    try:
        import threading

        from agent import registry

        registry.load_tools()
        threading.Thread(target=registry.connect_mcp, daemon=True).start()
        threading.Thread(target=_warm_models, daemon=True, name="warm-models").start()
    except Exception as error:
        print("tool load warning:", error, flush=True)
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"FireBull web UI on http://{HOST}:{PORT}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()