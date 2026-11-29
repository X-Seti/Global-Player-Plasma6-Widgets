#!/usr/bin/env bash
# X-Seti - Nov 2026 - Global Player - system-wide install layout for distro packages
#
# Used by the Arch PKGBUILD, the RPM .spec and debian/rules so every package installs
# the same files in the same places:
#
#   /usr/share/plasma/plasmoids/org.mooheda.globalplayer/          the widget (same layout as the
#       metadata.json, contents/ui/main.qml                          KDE Store .plasmoid)
#       contents/code/setup-daemon.sh, contents/code/daemon/...      bundled daemon
#   /usr/lib/systemd/user/gpd.service                               the daemon as a user service
#   /usr/share/icons/hicolor/scalable/apps/org.mooheda.globalplayer.svg
#
#   install-system.sh <destdir> [prefix]      e.g.  install-system.sh "$pkgdir" /usr
set -euo pipefail

DESTDIR="${1:?usage: install-system.sh <destdir> [prefix]}"
PREFIX="${2:-/usr}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ID="org.mooheda.globalplayer"

WIDGET="$PREFIX/share/plasma/plasmoids/$ID"
W="$DESTDIR$WIDGET"

install -Dm644 "$ROOT/$ID/v6/metadata.json"          "$W/metadata.json"
install -Dm644 "$ROOT/plasma_versions/plasma6_main_qml" "$W/contents/ui/main.qml"
install -Dm755 "$ROOT/packaging/setup-daemon.sh"     "$W/contents/code/setup-daemon.sh"

# daemon: python files, station list, plugins, icon - no caches
( cd "$ROOT/globalplayer-daemon" && find . -type f ! -path '*/__pycache__/*' ! -name '*.pyc' -print0 ) |
while IFS= read -r -d '' f; do
    install -Dm644 "$ROOT/globalplayer-daemon/$f" "$W/contents/code/daemon/${f#./}"
done

install -Dm644 "$ROOT/globalplayer-daemon/icons/$ID.svg" \
    "$DESTDIR$PREFIX/share/icons/hicolor/scalable/apps/$ID.svg"

install -d "$DESTDIR$PREFIX/lib/systemd/user"
cat > "$DESTDIR$PREFIX/lib/systemd/user/gpd.service" <<EOF
[Unit]
Description=Global Player daemon (radio, Deezer/Spotify, media)
After=graphical-session.target

[Service]
Type=simple
ExecStart=/usr/bin/python3 $WIDGET/contents/code/daemon/gpd.py
Restart=on-failure
RestartSec=3

[Install]
WantedBy=default.target
EOF
chmod 644 "$DESTDIR$PREFIX/lib/systemd/user/gpd.service"
