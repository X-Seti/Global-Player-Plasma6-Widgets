#!/usr/bin/env bash
# X-Seti - Nov 2026 - Global Player - non-interactive updater
#
# Updates an existing install from this repo without the installer's questions:
#   * widget QML + metadata  -> ~/.local/share/plasma/plasmoids/org.mooheda.globalplayer/
#   * daemon (incl. services/) -> ~/globalplayer-daemon/   (your stations_static.json is kept)
# Only restarts what actually changed (gpd.service and/or plasmashell).
#
# Usage:
#   ./update.sh                 update widget + daemon using plasma6_main_qml (default)
#   ./update.sh 64|66|60|5      pick the QML: plasma6_4_main.qml / plasma6_6_main.qml /
#                               plasma6_main_qml / plasma5_main_qml
#   ./update.sh --widget-only   only the widget
#   ./update.sh --daemon-only   only the daemon
#   ./update.sh --dry-run       show what would change, change nothing
#   ./update.sh --no-restart    copy files but restart nothing
set -euo pipefail

SRC_DIR="$(cd "$(dirname "$0")" && pwd)"
PLASMOID_ID="org.mooheda.globalplayer"
PLASMOID_DST="${HOME}/.local/share/plasma/plasmoids/${PLASMOID_ID}"
DAEMON_SRC="${SRC_DIR}/globalplayer-daemon"
DAEMON_DST="${HOME}/globalplayer-daemon"

QML_VER="60"
DO_WIDGET=1
DO_DAEMON=1
DRY_RUN=0
RESTART=1

usage() { sed -n '2,17p' "$0" | sed 's/^# \{0,1\}//'; exit "${1:-0}"; }

for arg in "$@"; do
    case "$arg" in
        64|66|60|5)      QML_VER="$arg" ;;
        --widget-only)   DO_DAEMON=0 ;;
        --daemon-only)   DO_WIDGET=0 ;;
        --dry-run|-n)    DRY_RUN=1 ;;
        --no-restart)    RESTART=0 ;;
        -h|--help)       usage 0 ;;
        *) echo "Unknown option: $arg"; usage 1 ;;
    esac
done

case "$QML_VER" in
    60) QML_SRC="${SRC_DIR}/plasma_versions/plasma6_main_qml";   META_DIR="${SRC_DIR}/${PLASMOID_ID}/v6" ;;
    64) QML_SRC="${SRC_DIR}/plasma_versions/plasma6_4_main.qml"; META_DIR="${SRC_DIR}/${PLASMOID_ID}/v6" ;;
    66) QML_SRC="${SRC_DIR}/plasma_versions/plasma6_6_main.qml"; META_DIR="${SRC_DIR}/${PLASMOID_ID}/v6" ;;
    5)  QML_SRC="${SRC_DIR}/plasma_versions/plasma5_main_qml";   META_DIR="${SRC_DIR}/${PLASMOID_ID}/v5" ;;
esac

say()  { echo "[+] $*"; }
warn() { echo "[!] $*"; }
run()  { if [ "$DRY_RUN" = 1 ]; then echo "    (dry-run) $*"; else "$@"; fi; }

# copy_if_changed SRC DST  -> returns 0 if DST was (or would be) changed
copy_if_changed() {
    local src="$1" dst="$2"
    [ -f "$src" ] || return 1
    if [ -f "$dst" ] && cmp -s "$src" "$dst"; then
        return 1
    fi
    echo "    ~ $(basename "$dst")"
    run mkdir -p "$(dirname "$dst")"
    run cp -f "$src" "$dst"
    return 0
}

echo "🎵 Global Player update"
echo "======================="

if [ ! -d "$PLASMOID_DST" ] && [ ! -d "$DAEMON_DST" ]; then
    warn "No existing install found. Run ./install.sh first."
    exit 1
fi

WIDGET_CHANGED=0
DAEMON_CHANGED=0

# ---------------------------------------------------------------- widget
if [ "$DO_WIDGET" = 1 ]; then
    if [ ! -f "$QML_SRC" ]; then
        warn "QML source not found: $QML_SRC"
        exit 1
    fi
    say "Widget: $(basename "$QML_SRC") -> ${PLASMOID_DST}"
    copy_if_changed "$QML_SRC" "${PLASMOID_DST}/contents/ui/main.qml" && WIDGET_CHANGED=1
    for m in metadata.json metadata.desktop; do
        copy_if_changed "${META_DIR}/${m}" "${PLASMOID_DST}/${m}" && WIDGET_CHANGED=1
    done
    # Global Player icon (panel / Add Widgets / Deezer window / notifications)
    copy_if_changed "${SRC_DIR}/globalplayer-daemon/icons/org.mooheda.globalplayer.svg" \
        "${HOME}/.local/share/icons/hicolor/scalable/apps/org.mooheda.globalplayer.svg" && WIDGET_CHANGED=1
    [ "$WIDGET_CHANGED" = 1 ] || echo "    = up to date"
fi

# ---------------------------------------------------------------- daemon
if [ "$DO_DAEMON" = 1 ]; then
    if [ ! -d "$DAEMON_SRC" ]; then
        warn "Daemon source not found: $DAEMON_SRC"
        exit 1
    fi
    say "Daemon: ${DAEMON_SRC} -> ${DAEMON_DST}"
    command -v rsync >/dev/null 2>&1 || { warn "rsync is required"; exit 1; }
    RSYNC_OPTS=(-a --itemize-changes --exclude '__pycache__/' --exclude '*.pyc')
    # Keep the user's installed station list (chosen preset / own edits)
    if [ -f "${DAEMON_DST}/stations_static.json" ]; then
        RSYNC_OPTS+=(--exclude 'stations_static.json')
    fi
    [ "$DRY_RUN" = 1 ] && RSYNC_OPTS+=(--dry-run)
    mkdir -p "$DAEMON_DST" 2>/dev/null || true
    CHANGES="$(rsync "${RSYNC_OPTS[@]}" "${DAEMON_SRC}/" "${DAEMON_DST}/" | grep -v '^\.d' || true)"
    if [ -n "$CHANGES" ]; then
        DAEMON_CHANGED=1
        echo "$CHANGES" | awk '{print "    ~ " $2}'
    else
        echo "    = up to date"
    fi
    # A KDE Store install has a second copy of the daemon inside the widget, and the widget's
    # "Restart service" button starts that one: keep it the same, or the button goes back to an old daemon
    BUNDLED="${PLASMOID_DST}/contents/code/daemon"
    if [ -d "$BUNDLED" ]; then
        BUNDLE_CHANGES="$(rsync "${RSYNC_OPTS[@]}" "${DAEMON_SRC}/" "${BUNDLED}/" | grep -v '^\.d' || true)"
        if [ -n "$BUNDLE_CHANGES" ]; then
            DAEMON_CHANGED=1
            say "Daemon copy inside the widget"
            echo "$BUNDLE_CHANGES" | awk '{print "    ~ " $2}'
        fi
    fi
    if [ -f "${SRC_DIR}/gpd.service" ]; then
        if copy_if_changed "${SRC_DIR}/gpd.service" "${HOME}/.config/systemd/user/gpd.service"; then
            DAEMON_CHANGED=1
            run systemctl --user daemon-reload || true
        fi
    fi
fi

# ---------------------------------------------------------------- restarts
if [ "$DRY_RUN" = 1 ]; then
    echo ""
    [ "$DAEMON_CHANGED" = 1 ] && echo "Would restart gpd.service"
    [ "$WIDGET_CHANGED" = 1 ] && echo "Would restart plasmashell"
    [ "$DAEMON_CHANGED$WIDGET_CHANGED" = "00" ] && echo "Nothing to do."
    exit 0
fi

if [ "$RESTART" = 1 ] && [ "$DAEMON_CHANGED" = 1 ]; then
    say "Restarting gpd.service"
    if systemctl --user restart gpd.service; then
        sleep 1
        if systemctl --user is-active gpd.service >/dev/null 2>&1; then
            echo "    ✓ running"
        else
            warn "gpd.service failed to start - see: journalctl --user -u gpd.service -n 50"
        fi
    else
        warn "Could not restart gpd.service (is it installed? run ./install.sh)"
    fi
fi

if [ "$RESTART" = 1 ] && [ "$WIDGET_CHANGED" = 1 ]; then
    say "Restarting plasmashell"
    # Drop compiled QML so the new main.qml is really picked up
    rm -rf "${HOME}/.cache/plasmashell/qmlcache" 2>/dev/null || true
    if systemctl --user is-active plasma-plasmashell.service >/dev/null 2>&1; then
        systemctl --user restart plasma-plasmashell.service
    elif command -v kquitapp6 >/dev/null 2>&1; then
        kquitapp6 plasmashell 2>/dev/null || true
        sleep 1
        (command -v kstart >/dev/null 2>&1 && kstart plasmashell >/dev/null 2>&1) \
            || nohup plasmashell >/dev/null 2>&1 &
    else
        kquitapp5 plasmashell 2>/dev/null || pkill plasmashell 2>/dev/null || true
        sleep 1
        nohup plasmashell >/dev/null 2>&1 &
    fi
    echo "    ✓ restarted"
fi

if [ "$DAEMON_CHANGED$WIDGET_CHANGED" = "00" ]; then
    echo ""
    echo "✅ Already up to date."
else
    echo ""
    echo "✅ Update complete."
    [ "$RESTART" = 0 ] && echo "   (--no-restart: restart gpd.service / plasmashell yourself)"
fi
