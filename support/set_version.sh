#!/usr/bin/env bash
# X-Seti - Jun 2026 - Global Player - Version updater
# Usage: support/set_version.sh 3.3.1

set -euo pipefail

NEW_VER="${1:-}"
if [ -z "$NEW_VER" ]; then
    echo "Usage: $0 <version>  e.g. $0 3.3.1"
    exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "$0")/.." && pwd)"   # repo root

echo "Setting Global Player version to $NEW_VER ..."

# install.sh - header comment and APP_VER variable
sed -i "s/^# X-Seti - GlobalPlayer [0-9.]*/# X-Seti - GlobalPlayer ${NEW_VER}/" "$SCRIPT_DIR/install.sh"
sed -i "s/^APP_VER=.*/APP_VER=\"${NEW_VER}\"/" "$SCRIPT_DIR/install.sh"

# uninstall.sh
sed -i "s/Global Player v[0-9.]*/Global Player v${NEW_VER}/g" "$SCRIPT_DIR/uninstall.sh"

# support/install_fixed.sh
sed -i "s/GlobalPlayer [0-9.]*/GlobalPlayer ${NEW_VER}/" "$SCRIPT_DIR/support/install_fixed.sh"
sed -i "s/Global Player v[0-9.]*/Global Player v${NEW_VER}/g" "$SCRIPT_DIR/support/install_fixed.sh"

# metadata files
sed -i "s/X-KDE-PluginInfo-Version=.*/X-KDE-PluginInfo-Version=${NEW_VER}/" "$SCRIPT_DIR/org.mooheda.globalplayer/v5/metadata.desktop"
sed -i "s/X-KDE-PluginInfo-Version=.*/X-KDE-PluginInfo-Version=${NEW_VER}/" "$SCRIPT_DIR/org.mooheda.globalplayer/v6/metadata.desktop"
sed -i "s/\"Version\": \"[0-9.]*\"/\"Version\": \"${NEW_VER}\"/" "$SCRIPT_DIR/org.mooheda.globalplayer/v6/metadata.json"

# QML - appVers property
sed -i "s/readonly property string appVers: \"[0-9.]*\"/readonly property string appVers: \"${NEW_VER}\"/" "$SCRIPT_DIR/plasma_versions/plasma6_4_main.qml"

# daemon (reported to the widget, which offers "Restart service" when they differ)
sed -i "s/^VERSION = \"[0-9.]*\"/VERSION = \"${NEW_VER}\"/" "$SCRIPT_DIR/globalplayer-daemon/gpd.py"

# distro packages (AUR, RPM, Debian/Ubuntu)
sed -i "s/^pkgver=.*/pkgver=${NEW_VER}/; s/^pkgrel=.*/pkgrel=1/" "$SCRIPT_DIR/packaging/arch/PKGBUILD"
sed -i "s/^Version: .*/Version:        ${NEW_VER}/; s/^Release: .*/Release:        1%{?dist}/" \
    "$SCRIPT_DIR/packaging/rpm/plasma6-applets-global-player.spec"
CL="$SCRIPT_DIR/packaging/debian/changelog"
if ! head -1 "$CL" | grep -q "(${NEW_VER})"; then
    { echo "plasma6-applets-global-player (${NEW_VER}) unstable; urgency=medium"; echo
      echo "  * New upstream version ${NEW_VER}."; echo
      echo " -- $(sed -n 's/^ -- \(.*>\).*/\1/p' "$CL" | head -1)  $(date -R)"; echo
      cat "$CL"; } > "$CL.new" && mv "$CL.new" "$CL"
    echo "   (add the RPM %changelog entry for ${NEW_VER} by hand)"
fi

echo "Done. Files updated:"
grep -rn "3\.\|APP_VER\|appVers\|PluginInfo-Version" "$SCRIPT_DIR" \
    --include="*.sh" --include="*.qml" --include="*.json" --include="*.desktop" \
    | grep -E "(APP_VER=|appVers:|PluginInfo-Version=|${NEW_VER})" \
    | grep -v ".git"
