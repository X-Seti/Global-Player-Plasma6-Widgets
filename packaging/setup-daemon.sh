#!/usr/bin/env bash
# X-Seti - Nov 2026 - Global Player - one-time service setup for the KDE Store widget
#
# Shipped inside the widget as contents/code/setup-daemon.sh, next to the bundled
# daemon in contents/code/daemon/. Run by the widget's "Set up service" button (or by hand):
#   * checks the packages the daemon needs and prints the install command for this distro
#   * writes ~/.config/systemd/user/gpd.service pointing at the bundled daemon, enables and
#     starts it (re-run after a widget update to restart the new daemon)
#   * installs the Global Player icon
#
#   setup-daemon.sh            set up / restart
#   setup-daemon.sh --check    only check packages
#   setup-daemon.sh --remove   stop and remove the service (the widget stays)
#
# Output lines for the widget:  GP-MISSING-REQUIRED: ...   GP-MISSING-OPTIONAL: ...
#   GP-INSTALL-CMD: ...   GP-SETUP-OK   GP-SETUP-FAILED: reason   GP-REMOVED
set -u

HERE="$(cd "$(dirname "$0")" && pwd)"
DAEMON="$HERE/daemon/gpd.py"
UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
UNIT="$UNIT_DIR/gpd.service"
MODE="${1:-setup}"

# Installed from a distro package (AUR, .deb, .rpm)? Then the package already ships
# /usr/lib/systemd/user/gpd.service pointing at this daemon - enable that one instead of
# writing a copy into ~/.config.
SYSTEM_UNIT=""
for d in /usr/lib/systemd/user /lib/systemd/user; do
    if [ -f "$d/gpd.service" ] && grep -qF "$DAEMON" "$d/gpd.service"; then
        SYSTEM_UNIT="$d/gpd.service"; break
    fi
done

# ---------------------------------------------------------------- package names per distro
if command -v pacman >/dev/null 2>&1; then
    PM="pacman"; INSTALL="sudo pacman -S --needed"
elif command -v apt-get >/dev/null 2>&1; then
    PM="apt"; INSTALL="sudo apt install"
elif command -v dnf >/dev/null 2>&1; then
    PM="dnf"; INSTALL="sudo dnf install"
elif command -v zypper >/dev/null 2>&1; then
    PM="zypper"; INSTALL="sudo zypper install"
else
    PM=""; INSTALL=""
fi

pkg() {  # pkg <arch> <debian> <fedora> <opensuse>
    case "$PM" in
        pacman) echo "$1" ;; apt) echo "$2" ;; dnf) echo "$3" ;; zypper) echo "$4" ;; *) echo "$1" ;;
    esac
}

py_has() { python3 -c "import $1" >/dev/null 2>&1; }

REQUIRED=()
OPTIONAL=()        # package names that go in the install command
OPTIONAL_NOTE=()   # shown, but not in the command (names differ too much between distros)
command -v python3 >/dev/null 2>&1 || REQUIRED+=("$(pkg python python3 python3 python3)")
command -v mpv >/dev/null 2>&1 || REQUIRED+=("mpv")
py_has dbus || REQUIRED+=("$(pkg python-dbus python3-dbus python3-dbus python3-dbus-python)")
py_has gi || REQUIRED+=("$(pkg python-gobject python3-gi python3-gobject python3-gobject)")
py_has requests || REQUIRED+=("$(pkg python-requests python3-requests python3-requests python3-requests)")
# optional extras
command -v parec >/dev/null 2>&1 || command -v pw-record >/dev/null 2>&1 \
    || OPTIONAL+=("$(pkg libpulse pulseaudio-utils pulseaudio-utils pulseaudio-utils)")
py_has numpy || OPTIONAL+=("$(pkg python-numpy python3-numpy python3-numpy python3-numpy)")
if ! python3 -c "import PyQt6.QtWebEngineWidgets" >/dev/null 2>&1; then
    if [ "$PM" = "pacman" ]; then OPTIONAL+=("python-pyqt6-webengine")
    else OPTIONAL_NOTE+=("PyQt6-WebEngine(for-Deezer)"); fi
fi
if [ "$PM" = "pacman" ] && ! pacman -Q qt6-multimedia-ffmpeg >/dev/null 2>&1; then
    OPTIONAL+=("qt6-multimedia-ffmpeg")
fi

[ ${#REQUIRED[@]} -gt 0 ] && echo "GP-MISSING-REQUIRED: ${REQUIRED[*]}"
if [ $(( ${#OPTIONAL[@]} + ${#OPTIONAL_NOTE[@]} )) -gt 0 ]; then
    echo "GP-MISSING-OPTIONAL: ${OPTIONAL[*]:-} ${OPTIONAL_NOTE[*]:-}" | tr -s ' ' | sed 's/ *$//'
fi
if [ $(( ${#REQUIRED[@]} + ${#OPTIONAL[@]} )) -gt 0 ] && [ -n "$INSTALL" ]; then
    echo "GP-INSTALL-CMD: $INSTALL ${REQUIRED[*]} ${OPTIONAL[*]}" | tr -s ' ' | sed 's/ *$//'
fi
[ "$MODE" = "--check" ] && exit 0

# ---------------------------------------------------------------- remove
if [ "$MODE" = "--remove" ]; then
    systemctl --user disable --now gpd.service >/dev/null 2>&1
    rm -f "$UNIT"
    systemctl --user daemon-reload >/dev/null 2>&1
    echo "GP-REMOVED"
    exit 0
fi

# ---------------------------------------------------------------- setup
if [ ! -f "$DAEMON" ]; then
    echo "GP-SETUP-FAILED: daemon not found at $DAEMON"
    exit 1
fi
if [ ${#REQUIRED[@]} -gt 0 ]; then
    echo "GP-SETUP-FAILED: install the required packages first"
    exit 2
fi
command -v systemctl >/dev/null 2>&1 || { echo "GP-SETUP-FAILED: systemctl not found"; exit 1; }

if [ -n "$SYSTEM_UNIT" ]; then
    # a unit in ~/.config overrides the packaged one - move an old one out of the way
    if [ -f "$UNIT" ]; then
        mv -f "$UNIT" "$UNIT.before-package"
        systemctl --user disable gpd.service >/dev/null 2>&1
    fi
else
mkdir -p "$UNIT_DIR"
cat > "$UNIT.tmp" <<EOF
[Unit]
Description=Global Player daemon (radio, Deezer/Spotify, media)
After=graphical-session.target

[Service]
Type=simple
ExecStart=/usr/bin/env python3 "$DAEMON"
Restart=on-failure
RestartSec=3

[Install]
WantedBy=default.target
EOF
mv -f "$UNIT.tmp" "$UNIT"

# icon for the widget, panel, Deezer window and notifications
ICON_SRC="$HERE/daemon/icons/org.mooheda.globalplayer.svg"
if [ -f "$ICON_SRC" ]; then
    mkdir -p "$HOME/.local/share/icons/hicolor/scalable/apps"
    cp -f "$ICON_SRC" "$HOME/.local/share/icons/hicolor/scalable/apps/org.mooheda.globalplayer.svg"
fi
fi   # end: no packaged unit

systemctl --user daemon-reload
systemctl --user enable gpd.service >/dev/null 2>&1
if ! systemctl --user restart gpd.service; then
    echo "GP-SETUP-FAILED: systemctl could not start gpd.service"
    exit 1
fi
sleep 2
if systemctl --user is-active gpd.service >/dev/null 2>&1; then
    echo "GP-SETUP-OK"
else
    echo "GP-SETUP-FAILED: service did not stay running - see: journalctl --user -u gpd.service -n 30"
    exit 1
fi
