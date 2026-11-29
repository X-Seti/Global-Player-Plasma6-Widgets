#!/usr/bin/env bash
# X-Seti - Nov 2026 - Global Player - build the Fedora/openSUSE package
#
# Makes dist/plasma6-applets-global-player-<version>-1.noarch.rpm (and the .src.rpm for COPR)
# from the files in this repo.
# Needs: rpm-build  (Fedora: sudo dnf install rpm-build systemd-rpm-macros; Arch: sudo pacman -S rpm-tools)
# Install:  sudo dnf install ./dist/plasma6-applets-global-player-*.noarch.rpm
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SPEC="$ROOT/packaging/rpm/plasma6-applets-global-player.spec"
command -v rpmbuild >/dev/null || { echo "✗ needs rpmbuild (rpm-build)"; exit 1; }
VER="$(sed -n 's/^Version: *//p' "$SPEC")"
TOP="Global-Player-Plasma6-Widgets-$VER"

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
mkdir -p "$STAGE"/{SOURCES,SPECS,BUILD,RPMS,SRPMS,src/$TOP}
if git -C "$ROOT" rev-parse >/dev/null 2>&1; then
    ( cd "$ROOT" && git ls-files -z --cached --others --exclude-standard | xargs -0 tar -cf - ) | tar -xf - -C "$STAGE/src/$TOP"
else
    ( cd "$ROOT" && tar --exclude=dist --exclude=.git -cf - . ) | tar -xf - -C "$STAGE/src/$TOP"
fi
tar -czf "$STAGE/SOURCES/$TOP.tar.gz" -C "$STAGE/src" "$TOP"

# systemd-rpm-macros may be missing outside Fedora: define the one macro the spec uses
EXTRA=()
[ "$(rpm --eval '%{_userunitdir}')" = '%{_userunitdir}' ] && EXTRA=(--define "_userunitdir /usr/lib/systemd/user")
rpmbuild -ba "$SPEC" --define "_topdir $STAGE" "${EXTRA[@]}" --nodeps \
    >"$STAGE/build.log" 2>&1 || { tail -30 "$STAGE/build.log"; exit 1; }
mkdir -p "$ROOT/dist"
find "$STAGE/RPMS" "$STAGE/SRPMS" -name '*.rpm' -exec mv {} "$ROOT/dist/" \;
ls -1 "$ROOT"/dist/*.rpm | sed 's/^/✅ Built /'
