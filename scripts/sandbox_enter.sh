#!/usr/bin/env bash
# Enter the sandbox rootfs. Run this under:
#   unshare --user --map-root-user --mount --pid --fork scripts/sandbox_enter.sh <rootfs> <workspace> <cwd-in-sandbox>
# The command is read from stdin.
set -u

ROOTFS="$1"
WORK="$2"
CDIR="$3"

# A fresh proc for this private PID namespace: only sandbox processes are visible.
mount -t proc proc "$ROOTFS/proc" || exit 1
mount -t tmpfs tmpfs "$ROOTFS/dev"
for dev in null zero random urandom tty; do
  touch "$ROOTFS/dev/$dev"
  mount --bind "/dev/$dev" "$ROOTFS/dev/$dev"
done
mkdir -p "$ROOTFS/dev/pts" "$ROOTFS/dev/shm" "$ROOTFS/run" "$ROOTFS/work" "$ROOTFS/tmp/.X11-unix"
mount -t tmpfs tmpfs "$ROOTFS/tmp"
mount --bind "$WORK" "$ROOTFS/work"

exec chroot "$ROOTFS" /bin/bash -c "cd '$CDIR' 2>/dev/null || cd /work; exec /bin/bash -s"
