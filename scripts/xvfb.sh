#!/usr/bin/env bash
# Start a virtual X display (Xvfb) without root.
# Xvfb calls /usr/bin/xkbcomp directly. So we start it in a private mount
# namespace where /usr/bin is a symlink tree that also holds our xkbcomp.
# Usage: scripts/xvfb.sh [display-number] [geometry]
set -u

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LIBS="$ROOT/.browser-libs"
DISPLAY_NUM="${1:-99}"
SCREEN="${2:-1280x800x24}"

export LD_LIBRARY_PATH="$LIBS/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export FONTCONFIG_FILE="$LIBS/etc/fonts/fonts.conf"
export PATH="$LIBS/usr/bin:$PATH"

if [ ! -x "$LIBS/usr/bin/Xvfb" ]; then
  echo "Xvfb is missing. Run: python3 scripts/fetch_browser_libs.py .browser-libs"
  exit 1
fi

if xdpyinfo -display ":$DISPLAY_NUM" >/dev/null 2>&1; then
  echo "Display :$DISPLAY_NUM is already up"
  exit 0
fi

FAKEBIN=/tmp/agent_fakebin
mkdir -p "$FAKEBIN"
for f in /usr/bin/*; do
  name="$(basename "$f")"
  if [ ! -e "$FAKEBIN/$name" ] && [ ! -L "$FAKEBIN/$name" ]; then
    ln -s "$f" "$FAKEBIN/$name"
  fi
done
ln -sfn "$LIBS/usr/bin/xkbcomp" "$FAKEBIN/xkbcomp"

unshare --user --map-root-user --mount --fork bash -c "
  mount --bind '$FAKEBIN' /usr/bin || exit 1
  export PATH='$FAKEBIN:$LIBS/usr/bin:/usr/bin:/bin'
  exec Xvfb :$DISPLAY_NUM -screen 0 $SCREEN -xkbdir '$LIBS/usr/share/X11/xkb' -nolisten tcp
" >/tmp/xvfb.log 2>&1 &

for _ in 1 2 3 4 5 6 7 8; do
  sleep 1
  if xdpyinfo -display ":$DISPLAY_NUM" >/dev/null 2>&1; then
    echo "Display :$DISPLAY_NUM is up ($SCREEN)"
    exit 0
  fi
done

echo "Xvfb failed. Log:"
tail -8 /tmp/xvfb.log
exit 1
