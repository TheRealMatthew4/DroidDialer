#!/bin/sh
# Usage: tests/flatpak.sh FILE.flatpak. Installs it into a temporary folder and tries it there against a simulated modem.
# Needs flatpak, mutter, xdg-desktop-portal and the GNOME runtime. Shows nothing on screen and keeps nothing.
FILE=$(realpath "$1"); cd "$(dirname "$0")/.." || exit 1
T=$(mktemp -d); mkdir -m700 "$T/run" "$T/home"
export HOME=$T/home XDG_RUNTIME_DIR=$T/run FLATPAK_USER_DIR=$T/flatpak PYTHONDONTWRITEBYTECODE=1 LANG=en_US.UTF-8
export XDG_CURRENT_DESKTOP=GNOME GSK_RENDERER=cairo
unset WAYLAND_DISPLAY DISPLAY XDG_DATA_HOME XDG_CONFIG_HOME XDG_CACHE_HOME PULSE_SERVER
flatpak install --user --noninteractive --no-deps --bundle "$FILE" > "$T/install" 2>&1 || cat "$T/install"
dbus-run-session -- sh -c 'export DBUS_SYSTEM_BUS_ADDRESS=$DBUS_SESSION_BUS_ADDRESS
    exec dbus-run-session -- timeout 55 mutter --headless --wayland --no-x11 --virtual-monitor 450x900 -- python3 tests/flatpak.py' \
    > "$T/log" 2>&1
grep -E "^ok|^FAIL|^all fine|^log of|portal:|Traceback|Error" "$T/log" || tail -30 "$T/log"
grep -q "^all fine" "$T/log"; R=$?
[ -n "$KEEP" ] && cp "$T/log" "$KEEP"
for m in $(grep -F " $T/" /proc/mounts | cut -d" " -f2); do fusermount3 -u "$m" 2>/dev/null || fusermount3 -uz "$m"; done
rm -rf --one-file-system "$T"
exit $R
