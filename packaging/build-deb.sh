#!/usr/bin/env bash
# X-Seti - Nov 2026 - Global Player - build the Debian/Ubuntu package
#
# Makes dist/plasma6-applets-global-player_<version>_all.deb from the files in this repo.
# Needs: dpkg-dev debhelper  (sudo apt install dpkg-dev debhelper)
# Install:  sudo apt install ./dist/plasma6-applets-global-player_*_all.deb
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
command -v dpkg-buildpackage >/dev/null || { echo "✗ needs dpkg-dev and debhelper"; exit 1; }

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
SRC="$STAGE/plasma6-applets-global-player"
mkdir -p "$SRC"
if git -C "$ROOT" rev-parse >/dev/null 2>&1; then
    # tracked and new (not ignored) files - what a release would contain
    ( cd "$ROOT" && git ls-files -z --cached --others --exclude-standard | xargs -0 tar -cf - ) | tar -xf - -C "$SRC"
else
    ( cd "$ROOT" && tar --exclude=dist --exclude=.git -cf - . ) | tar -xf - -C "$SRC"
fi
cp -r "$SRC/packaging/debian" "$SRC/debian"
chmod +x "$SRC/debian/rules"

( cd "$SRC" && dpkg-buildpackage -us -uc -b >"$STAGE/build.log" 2>&1 ) || { tail -30 "$STAGE/build.log"; exit 1; }
mkdir -p "$ROOT/dist"
mv "$STAGE"/*.deb "$ROOT/dist/"
ls -1 "$ROOT"/dist/*.deb | sed 's/^/✅ Built /'
