#!/usr/bin/env python3
"""Serve a live view of the virtual desktop as MJPEG, behind a token.

Env: LIVE_TOKEN (required), VDISPLAY (default 127.0.0.1:99), PORT (default 3100).
Open /?t=TOKEN once; the page keeps a cookie for the stream.
"""
import hmac
import os
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # for `agent`

from agent.system import ffmpeg  # noqa: E402

TOKEN = os.environ.get("LIVE_TOKEN", "")
VDISPLAY = os.environ.get("VDISPLAY", "127.0.0.1:99")
PORT = int(os.environ.get("PORT", "3100"))
GEOMETRY = "1280x800"

ASK = """<!doctype html><html><head><meta charset="utf-8"><title>Agent desktop</title></head>
<body style="font:14px system-ui;padding:32px;max-width:420px">
<h3>Token needed</h3><p>Paste the live view token to open the desktop.</p>
<form method="get"><input name="t" type="password" autofocus style="width:100%;padding:6px">
<button style="margin-top:8px">Open</button></form></body></html>""".encode()


def page(stream_path):
    return f"""<!doctype html><html><head><meta charset="utf-8"><title>Agent desktop</title>
<style>body{{margin:0;background:#111;color:#ddd;font:14px system-ui}}
header{{padding:8px 12px;background:#000}}img{{display:block;width:100%;max-width:1280px}}</style>
</head><body><header>Agent desktop &middot; {VDISPLAY}</header>
<img src="{stream_path}" alt="live desktop"></body></html>""".encode()


def _cookie_token(header):
    for part in header.split(";"):
        name, _, value = part.strip().partition("=")
        if name == "live_token":
            return value
    return ""


def _allowed(handler):
    given = (parse_qs(urlparse(handler.path).query).get("t") or [""])[0] or _cookie_token(
        handler.headers.get("Cookie", "")
    )
    return bool(TOKEN) and hmac.compare_digest(given, TOKEN)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if not _allowed(self):
            self.send_response(401)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(ASK)
            return

        if urlparse(self.path).path.startswith("/stream"):
            self._stream()
            return

        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Set-Cookie", f"live_token={TOKEN}; Path=/; HttpOnly; SameSite=Strict")
        self.end_headers()
        self.wfile.write(page(f"/stream.mjpg?t={TOKEN}"))

    def _stream(self):
        self.send_response(200)
        self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
        self.end_headers()
        encoder = subprocess.Popen(
            [
                ffmpeg(), "-hide_banner", "-loglevel", "error",
                "-f", "x11grab", "-framerate", "3", "-video_size", GEOMETRY,
                "-i", VDISPLAY, "-f", "mjpeg", "-q:v", "6", "-",
            ],
            stdout=subprocess.PIPE,
        )
        buffer = b""
        try:
            while True:
                chunk = encoder.stdout.read(8192)
                if not chunk:
                    break
                buffer += chunk
                while True:
                    start = buffer.find(b"\xff\xd8")
                    end = buffer.find(b"\xff\xd9", start + 2) if start >= 0 else -1
                    if start < 0 or end < 0:
                        break
                    frame = buffer[start : end + 2]
                    buffer = buffer[end + 2 :]
                    self.wfile.write(
                        b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                        + str(len(frame)).encode()
                        + b"\r\n\r\n"
                        + frame
                        + b"\r\n"
                    )
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            encoder.kill()

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    if not TOKEN:
        sys.exit("LIVE_TOKEN is empty. Set it in .env, or use the desktop tool.")
    if not ffmpeg():
        sys.exit("ffmpeg not found. Install it or set FFMPEG=/path/to/ffmpeg.")
    print(f"Live view on http://127.0.0.1:{PORT}/?t=<LIVE_TOKEN> (display {VDISPLAY})", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
