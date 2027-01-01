#!/usr/bin/env python3
"""Build a clean source zip of Firebull Agent.

Only code ships: agent/, scripts/, tests/, main.py, requirements.txt, README.md,
LICENSE. Never .env, walrus vault keys, cookies, workspace data, caches or old
zips. After writing, the zip is checked again and packaging fails if any
forbidden file got inside.

Usage: python scripts/package.py [out.zip]
"""
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parent / "firebull-agent-fixed.zip"

INCLUDE = ("agent", "scripts", "tests", ".github", "ui", "desktop", "plugins", "scripts/start_web.py",
           "main.py", "requirements.txt", "requirements-dev.txt", "Dockerfile", "README.md", "LICENSE",
           ".env.example", ".gitignore", ".dockerignore")
SKIP_DIRS = {"__pycache__", ".git", ".venv", "workspace", "node_modules", ".agentgit", ".sandbox",
             ".browser-libs"}
SKIP_NAMES = {".env", ".env.local", "vault.key", "vault.json", "browser_state.json", ".git"}
SKIP_SUFFIXES = (".pyc", ".pyo", ".log", ".zip", ".pid")


def wanted(path):
    if any(part in SKIP_DIRS for part in path.parts):
        return False
    if path.name in SKIP_NAMES:
        return False
    if path.name.startswith(".env") and path.name != ".env.example":
        return False
    if path.suffix in SKIP_SUFFIXES:
        return False
    return True


def forbidden(names):
    """Names inside the zip that must never ship."""
    bad = []
    for name in names:
        rel = name
        parts = rel.split("/")
        base = parts[-1]
        if any(part in SKIP_DIRS for part in parts[:-1]) or base in SKIP_DIRS:
            bad.append(name)
        elif base in SKIP_NAMES or (base.startswith(".env") and base != ".env.example"):
            bad.append(name)
        elif base.endswith(SKIP_SUFFIXES):
            bad.append(name)
    return bad


def main():
    files = []
    seen = set()
    for name in INCLUDE:
        top = ROOT / name
        if top.is_file():
            rel = top.relative_to(ROOT)
            if wanted(rel) and rel not in seen:
                seen.add(rel)
                files.append(top)
        elif top.is_dir():
            for path in sorted(top.rglob("*")):
                rel = path.relative_to(ROOT)
                if path.is_file() and not path.is_symlink() and wanted(rel) and rel not in seen:
                    seen.add(rel)
                    files.append(path)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in files:
            zf.write(path, str(path.relative_to(ROOT)))
    with zipfile.ZipFile(OUT) as zf:
        bad = forbidden(zf.namelist())
    if bad:
        OUT.unlink(missing_ok=True)
        print("PACKAGING FAILED: forbidden files inside:\n  " + "\n  ".join(bad[:30]), file=sys.stderr)
        sys.exit(1)
    print(f"{OUT}  ({len(files)} files, {OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
