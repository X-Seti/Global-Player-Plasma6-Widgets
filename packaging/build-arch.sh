#!/usr/bin/env bash
# X-Seti - Dec 2026 - Global Player - build the Arch / Garuda package from this repo
#
# The PKGBUILD (packaging/arch/) downloads the tagged release from GitHub, as the AUR does. This
# builds the same package from your working copy instead, so you can test before tagging:
# Makes dist/plasma6-applets-global-player-<version>-1-any.pkg.tar.zst
# (checksums are skipped: the PKGBUILD's sha256 is for the GitHub tag download, not this local copy;
#  dependency checks are skipped: nothing is compiled, and pacman checks them when you install)
# Install:  sudo pacman -U dist/plasma6-applets-global-player-*-any.pkg.tar.zst
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
command -v makepkg >/dev/null || { echo "✗ needs makepkg (Arch / Garuda)"; exit 1; }
VER="$(sed -n 's/^pkgver=//p' "$ROOT/packaging/arch/PKGBUILD")"
TOP="Global-Player-Plasma6-Widgets-$VER"

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
mkdir -p "$STAGE/src/$TOP"
if git -C "$ROOT" rev-parse >/dev/null 2>&1; then
    ( cd "$ROOT" && git ls-files -z --cached --others --exclude-standard | while IFS= read -r -d '' f; do if [ -e "$f" ]; then printf '%s\0' "$f"; fi; done | tar --null -T - -cf - ) | tar -xf - -C "$STAGE/src/$TOP"
else
    ( cd "$ROOT" && tar --exclude=dist --exclude=.git -cf - . ) | tar -xf - -C "$STAGE/src/$TOP"
fi
cp "$ROOT/packaging/arch/PKGBUILD" "$ROOT/packaging/arch/global-player.install" "$STAGE/"
tar -czf "$STAGE/plasma6-applets-global-player-$VER.tar.gz" -C "$STAGE/src" "$TOP"
( cd "$STAGE" && makepkg -f --noconfirm --skipchecksums --nodeps >"$STAGE/build.log" 2>&1 ) || { tail -30 "$STAGE/build.log"; exit 1; }
mkdir -p "$ROOT/dist"
mv "$STAGE"/*.pkg.tar.* "$ROOT/dist/"
ls -1 "$ROOT"/dist/*.pkg.tar.* | sed 's/^/✅ Built /'
