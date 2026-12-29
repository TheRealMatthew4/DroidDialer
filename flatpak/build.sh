#!/bin/sh
# Builds DroidDialer.flatpak files, for PCs (x86_64) and phones (aarch64), into the folder given or dist/.
# The app is plain Python, so nothing is compiled and only the flatpak program is needed.
# With REPO, a folder, the builds are added to that Flatpak repository; SIGN holds the flatpak options for signing them.
set -e
cd "$(dirname "$0")/.."
ID=io.github.therealmatthew4.DroidDialer
OUT=${1:-dist}
W=$(mktemp -d)
trap 'rm -rf "$W"' EXIT
mkdir -p "$OUT"
REPO=${REPO:-$W/repo}
URL=https://therealmatthew4.github.io/DroidDialer
for ARCH in ${ARCHES:-x86_64 aarch64}; do
    B=$W/$ARCH
    mkdir -p "$B/files" "$B/var/tmp"
    printf '[Application]\nname=%s\nruntime=org.gnome.Platform/%s/50\nsdk=org.gnome.Sdk/%s/50\n' $ID "$ARCH" "$ARCH" > "$B/metadata"
    make -s install PREFIX=/app DESTDIR="$W/root-$ARCH" SYSCONF=/app/etc
    rm -r "$W/root-$ARCH/app/etc"                   # starting with the desktop goes through the background portal here
    cp -r "$W/root-$ARCH/app/." "$B/files/"
    install -Dm644 LICENSE "$B/files/share/licenses/$ID/LICENSE"
    install -Dm644 LICENSE-icons "$B/files/share/licenses/$ID/LICENSE-icons"
    # wayland, x11, dri: the window. pulseaudio and "Manager": ringing, and choosing earpiece or speaker.
    # ModemManager: the calls. SensorProxy: dark screen at the ear. Feedback: ringing and vibration.
    flatpak build-finish "$B" --command=droiddialer \
        --share=ipc --socket=wayland --socket=fallback-x11 --device=dri \
        --socket=pulseaudio --env=PULSE_PROP=media.category=Manager \
        --system-talk-name=org.freedesktop.ModemManager1 --system-talk-name=net.hadess.SensorProxy \
        --talk-name=org.sigxcpu.Feedback --talk-name=org.mobian_project.CallAudio \
        --talk-name=org.freedesktop.Notifications --filesystem=xdg-music/Ringtones:create > /dev/null
    flatpak build-export --arch="$ARCH" $SIGN "$REPO" "$B" stable > /dev/null
    flatpak build-bundle --arch="$ARCH" --runtime-repo=https://dl.flathub.org/repo/flathub.flatpakrepo \
        --repo-url=$URL/repo/ --gpg-keys=flatpak/droiddialer.gpg "$REPO" "$OUT/DroidDialer-$ARCH.flatpak" $ID stable
    echo "$OUT/DroidDialer-$ARCH.flatpak"
done
