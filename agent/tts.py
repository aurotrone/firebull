"""Text to speech, locally and for free.

Tries, in order:
1. edge-tts (pip package, needs network) -> mp3
2. piper (binary on PATH) -> wav
3. None (no TTS available)

Returns a Path to an audio file, or None. Never raises.
"""
import os
import shutil
import subprocess
import time

from agent.paths import WS

OUT_DIR = WS / "tts"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def _edge_tts(text, target):
    binary = shutil.which("edge-tts") or shutil.which("edge_tts")
    if binary:
        try:
            subprocess.run([binary, "--text", text, "--write-media", str(target)],
                           check=True, timeout=120, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if target.exists() and target.stat().st_size > 0:
                return target
        except Exception:
            pass
    # Try python module
    try:
        async def _run():
            import edge_tts as et

            communicate = et.Communicate(text, "hi-IN-SwaraNeural")
            await communicate.save(str(target))

        import asyncio

        asyncio.run(_run())
        if target.exists() and target.stat().st_size > 0:
            return target
    except Exception:
        pass
    return None


def _piper(text, target):
    binary = shutil.which("piper") or shutil.which("piper-tts")
    if not binary:
        return None
    voice = os.environ.get("PIPER_VOICE", "")
    args = [binary, "--output_file", str(target)]
    if voice:
        args += ["--model", voice]
    try:
        subprocess.run(args, input=text.encode(), check=True, timeout=120,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if target.exists() and target.stat().st_size > 0:
            return target
    except Exception:
        pass
    return None


def speak(text, voice=None):
    text = (text or "").strip()
    if not text:
        return None
    text = text[:1500]
    stamp = int(time.time() * 1000)
    mp3 = OUT_DIR / f"tts_{stamp}.mp3"
    wav = OUT_DIR / f"tts_{stamp}.wav"
    # Try edge-tts first
    result = _edge_tts(text, mp3)
    if result:
        return result
    result = _piper(text, wav)
    if result:
        return result
    # Try espeak as last resort
    espeak = shutil.which("espeak") or shutil.which("espeak-ng")
    if espeak:
        try:
            subprocess.run([espeak, "-w", str(wav), text], check=True, timeout=120,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if wav.exists() and wav.stat().st_size > 0:
                return wav
        except Exception:
            pass
    return None
