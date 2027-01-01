"""Download the Chromium system libraries (with deps) from Ubuntu and unpack them into a local folder.

Use it when you cannot run apt as root, e.g. inside a locked container.
    python scripts/fetch_browser_libs.py .browser-libs
Then run with:
    LD_LIBRARY_PATH=$PWD/.browser-libs/usr/lib/x86_64-linux-gnu python tests/smoke.py
"""
import gzip
import os
import re
import subprocess
import sys
import urllib.request

BASE = "https://archive.ubuntu.com/ubuntu/"
DEBS = "/tmp/agent_debs"
BLACKLIST = {"libc6", "libgcc-s1", "libstdc++6", "libexpat1"}  # keep the host's newer libs
ROOTS = [
    "libx11-6", "libx11-xcb1", "libxcomposite1", "libxdamage1", "libxext6", "libxfixes3",
    "libxrandr2", "libasound2t64", "libatk1.0-0t64", "libatk-bridge2.0-0t64", "libatspi2.0-0t64",
    "libdbus-1-3", "libgbm1", "libglib2.0-0t64", "libnspr4", "libnss3", "libxcb1",
    "libxkbcommon0", "libpango-1.0-0", "libpangocairo-1.0-0", "libcairo2", "libcairo-gobject2",
    "libxrender1", "libxi6", "libxtst6", "libcups2t64", "libdrm2", "libxcb-dri3-0",
    "libxshmfence1", "libwayland-client0", "libexpat1",
    "fontconfig", "fontconfig-config", "fonts-dejavu-core",
    # Desktop (Xvfb) for the Phase 2 live view
    "xvfb", "x11-utils", "xauth", "x11-xkb-utils", "libxfont2", "libxkbfile1", "xkb-data", "libxt6",
]

FONTS_CONF = """<?xml version="1.0"?>
<!DOCTYPE fontconfig SYSTEM "fonts.dtd">
<fontconfig>
  <dir>{prefix}/usr/share/fonts</dir>
  <dir>/usr/share/fonts</dir>
  <cachedir>/tmp/agent_font_cache</cachedir>
  <include ignore_missing="yes">{prefix}/etc/fonts/conf.d</include>
</fontconfig>
"""


def load_index():
    index = {}
    for component in ("main", "universe"):
        url = f"{BASE}dists/noble/{component}/binary-amd64/Packages.gz"
        data = gzip.decompress(urllib.request.urlopen(url, timeout=120).read()).decode("utf-8", "replace")
        for block in data.split("\n\n"):
            fields, last = {}, None
            for line in block.splitlines():
                if line.startswith(" ") and last:
                    fields[last] += " " + line.strip()
                elif ":" in line:
                    key, value = line.split(":", 1)
                    fields[key.strip()] = value.strip()
                    last = key.strip()
            name = fields.get("Package")
            if name and name not in index:
                index[name] = fields
    return index


def dep_names(depends):
    for clause in re.split(r",", depends or ""):
        clause = clause.split("|")[0].strip()
        clause = re.sub(r"\(.*?\)", "", clause).strip()
        if clause and not clause.startswith("${"):
            yield clause.split(":")[0]


def main():
    prefix = sys.argv[1] if len(sys.argv) > 1 else ".browser-libs"
    os.makedirs(DEBS, exist_ok=True)
    os.makedirs(prefix, exist_ok=True)
    index = load_index()
    print(f"index: {len(index)} packages", flush=True)
    todo, seen = list(ROOTS), set()
    while todo:
        name = todo.pop(0)
        if name in seen:
            continue
        seen.add(name)
        if name in BLACKLIST:
            continue
        entry = index.get(name)
        if not entry:
            print(f"skip (not found): {name}", flush=True)
            continue
        filename = entry["Filename"]
        target = os.path.join(DEBS, os.path.basename(filename))
        if not os.path.exists(target):
            urllib.request.urlretrieve(BASE + filename, target)
        subprocess.run(["dpkg", "-x", target, prefix], check=True)
        for dep in dep_names(entry.get("Depends", "")):
            if dep not in seen:
                todo.append(dep)
    # An older run of this script may have unpacked libexpat, which shadows the
    # host's newer one and breaks Python. Remove the bundled copies.
    lib_dir = os.path.join(prefix, "usr", "lib", "x86_64-linux-gnu")
    if os.path.isdir(lib_dir):
        for name in os.listdir(lib_dir):
            if name.startswith(("libexpat.so", "libexpatw.so")):
                os.unlink(os.path.join(lib_dir, name))
    fonts_conf = os.path.join(prefix, "etc", "fonts", "fonts.conf")
    os.makedirs(os.path.dirname(fonts_conf), exist_ok=True)
    with open(fonts_conf, "w") as handle:
        handle.write(FONTS_CONF.format(prefix=os.path.abspath(prefix)))
    print("Libs at:", os.path.join(prefix, "usr/lib/x86_64-linux-gnu"))
    print("Fonts conf:", fonts_conf)


if __name__ == "__main__":
    main()
