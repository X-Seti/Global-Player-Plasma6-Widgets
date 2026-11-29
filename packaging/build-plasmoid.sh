#!/usr/bin/env bash
# X-Seti - Nov 2026 - Global Player - build the KDE Store package (.plasmoid)
#
# Makes dist/org.mooheda.globalplayer-<version>.plasmoid:
#   metadata.json
#   contents/ui/main.qml               <- plasma_versions/plasma6_main_qml
#   contents/code/daemon/...           <- globalplayer-daemon/ (bundled daemon)
#   contents/code/setup-daemon.sh      <- packaging/setup-daemon.sh ("Set up service" button)
#
# Upload the .plasmoid to https://store.kde.org (category: Plasma 6 Widgets).
# Test locally first:   kpackagetool6 -t Plasma/Applet -i dist/org.mooheda.globalplayer-*.plasmoid
#           (upgrade:   kpackagetool6 -t Plasma/Applet -u dist/org.mooheda.globalplayer-*.plasmoid)
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ID="org.mooheda.globalplayer"
META="$ROOT/$ID/v6/metadata.json"
QML="$ROOT/plasma_versions/plasma6_main_qml"
DAEMON="$ROOT/globalplayer-daemon"
SETUP="$ROOT/packaging/setup-daemon.sh"

VER="$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['KPlugin']['Version'])" "$META")"
OUT_DIR="$ROOT/dist"
OUT="$OUT_DIR/$ID-$VER.plasmoid"

for f in "$META" "$QML" "$SETUP" "$DAEMON/gpd.py"; do
    [ -e "$f" ] || { echo "✗ missing: $f"; exit 1; }
done

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
PKG="$STAGE/$ID"
mkdir -p "$PKG/contents/ui" "$PKG/contents/code"

cp "$META" "$PKG/metadata.json"
cp "$QML" "$PKG/contents/ui/main.qml"
cp "$SETUP" "$PKG/contents/code/setup-daemon.sh"
chmod +x "$PKG/contents/code/setup-daemon.sh"
mkdir -p "$PKG/contents/code/daemon"
( cd "$DAEMON" && tar --exclude='__pycache__' --exclude='*.pyc' -cf - . ) | ( cd "$PKG/contents/code/daemon" && tar -xf - )

mkdir -p "$OUT_DIR"
rm -f "$OUT"
# .plasmoid = zip with metadata.json at the top level
python3 - "$PKG" "$OUT" <<'EOF'
import os, sys, zipfile
src, out = sys.argv[1], sys.argv[2]
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for root, dirs, files in os.walk(src):
        dirs.sort()
        for name in sorted(files):
            full = os.path.join(root, name)
            rel = os.path.relpath(full, src)
            info = zipfile.ZipInfo.from_file(full, rel)
            info.compress_type = zipfile.ZIP_DEFLATED
            with open(full, "rb") as f:
                z.writestr(info, f.read())
EOF

echo "✅ Built $OUT"
python3 - "$OUT" <<'EOF'
import sys, zipfile
z = zipfile.ZipFile(sys.argv[1])
names = z.namelist()
need = ["metadata.json", "contents/ui/main.qml", "contents/code/setup-daemon.sh", "contents/code/daemon/gpd.py"]
missing = [n for n in need if n not in names]
size = sum(i.file_size for i in z.infolist())
print(f"   {len(names)} files, {size/1024:.0f} KiB unpacked" + (f" - MISSING: {missing}" if missing else ""))
sys.exit(1 if missing else 0)
EOF
echo "   Test:   kpackagetool6 -t Plasma/Applet -i \"$OUT\"   (or -u to upgrade)"
echo "   Upload: https://store.kde.org  -> Add product -> Plasma 6 Widgets"
