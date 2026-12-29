#!/bin/sh
# Usage: tests/screens.sh FOLDER. Needs labwc, wlr-randr, grim and an installed droiddialer. Shows nothing on screen.
cd "$(dirname "$0")/.." || exit 1
OUT=$(realpath "$1"); T=$(mktemp -d); mkdir -m700 "$T/run" "$T/home" "$T/cfg" "$T/bin"
cp tests/pactl "$T/bin/"
export HOME=$T/home XDG_RUNTIME_DIR=$T/run FAKE_SOUND=$T/sound PATH="$T/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 LANG=en_US.UTF-8
export WLR_BACKENDS=headless WLR_RENDERER=pixman WLR_LIBINPUT_NO_DEVICES=1 GSK_RENDERER=cairo GDK_BACKEND=wayland
unset WAYLAND_DISPLAY DISPLAY XDG_DATA_HOME
printf '%s\n' '<labwc_config><windowRules><windowRule identifier="*" serverDecoration="no"><action name="Maximize"/></windowRule></windowRules></labwc_config>' > "$T/cfg/rc.xml"
printf 'wlr-randr --output HEADLESS-1 --custom-mode 1080x2160 --scale 2.4\npython3 tests/screens.py %s > %s/log 2>&1\nkill $LABWC_PID\n' "$OUT" "$OUT" > "$T/go"
dbus-run-session -- sh -c "export DBUS_SYSTEM_BUS_ADDRESS=\$DBUS_SESSION_BUS_ADDRESS; timeout 60 labwc -C $T/cfg -S 'sh $T/go'" > "$T/compositor" 2>&1
cat "$OUT/log"; rm -rf "$T"
