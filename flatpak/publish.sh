#!/bin/sh
# Adds this version to the Flatpak repository in the pages folder (a checkout of the gh-pages branch) and signs it.
# Usage: flatpak/publish.sh PAGES_FOLDER KEY_FOLDER. Nothing is uploaded; commit and push the pages folder for that.
set -e
cd "$(dirname "$0")/.."
PAGES=$(realpath "$1"); KEYS=$(realpath "$2")
URL=https://therealmatthew4.github.io/DroidDialer
ID=io.github.therealmatthew4.DroidDialer
KEY=$(gpg --homedir "$KEYS" --list-secret-keys --with-colons | awk -F: '$1 == "fpr" {print $10; exit}')
SIGN="--gpg-sign=$KEY --gpg-homedir=$KEYS"; export SIGN
# in the temporary folder, as flatpak waits for the disk after every small file
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
REPO=$T/repo; export REPO
[ -d "$PAGES/repo" ] && cp -r "$PAGES/repo" "$REPO"
# git does not keep empty folders, but the repository needs these
[ -d "$REPO" ] && mkdir -p "$REPO/refs/heads" "$REPO/refs/mirrors" "$REPO/refs/remotes" "$REPO/tmp" "$REPO/state" "$REPO/extensions"
flatpak/build.sh dist
flatpak build-update-repo $SIGN --title=DroidDialer --comment="A phone app for Linux phones" \
    --homepage=https://github.com/TheRealMatthew4/DroidDialer --default-branch=stable --gpg-import=flatpak/droiddialer.gpg \
    --generate-static-deltas --prune "$REPO"
rm -rf "$PAGES/repo"
cp -r "$REPO" "$PAGES/repo"
rm -rf "$PAGES/repo/.lock" "$PAGES/repo/tmp"
B64=$(base64 -w0 flatpak/droiddialer.gpg)
printf '[Flatpak Repo]\nTitle=DroidDialer\nUrl=%s/repo/\nHomepage=https://github.com/TheRealMatthew4/DroidDialer\nComment=A phone app for Linux phones\nGPGKey=%s\n' \
    "$URL" "$B64" > "$PAGES/DroidDialer.flatpakrepo"
printf '[Flatpak Ref]\nName=%s\nBranch=stable\nTitle=DroidDialer\nIsRuntime=false\nUrl=%s/repo/\nSuggestRemoteName=droiddialer\nRuntimeRepo=https://dl.flathub.org/repo/flathub.flatpakrepo\nGPGKey=%s\n' \
    $ID "$URL" "$B64" > "$PAGES/DroidDialer.flatpakref"
touch "$PAGES/.nojekyll"
