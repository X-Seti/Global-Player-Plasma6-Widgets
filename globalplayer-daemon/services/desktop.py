#X-Seti - Dec 2026 - GlobalPlayer - find the desktop session
"""
gpd.service starts at login, often before Plasma has told systemd which display it uses, so
the daemon's own environment has no WAYLAND_DISPLAY / DISPLAY. Anything it opened after that
(the Deezer window, a browser for Spotify, the radio sign-in) crashed or did nothing.

Call refresh_env() just before opening a window: it copies the session's current values into
this process, and every program started afterwards inherits them.
"""
import os, glob, stat, subprocess

KEYS = ("WAYLAND_DISPLAY", "DISPLAY", "XAUTHORITY", "XDG_SESSION_TYPE", "XDG_CURRENT_DESKTOP",
        "XDG_SESSION_DESKTOP", "KDE_FULL_SESSION", "KDE_SESSION_VERSION", "XDG_DATA_DIRS",
        "XDG_CONFIG_DIRS", "DESKTOP_SESSION", "QT_QPA_PLATFORMTHEME")


def refresh_env():
    """Update os.environ from the user session. Returns True if a display is known."""
    try:
        p = subprocess.run(["systemctl", "--user", "show-environment"],
                           capture_output=True, text=True, timeout=3)
        for line in p.stdout.splitlines():
            key, sep, value = line.partition("=")
            if sep and key in KEYS and value and not value.startswith("$'"):
                os.environ[key] = value
    except Exception:
        pass
    if not os.environ.get("WAYLAND_DISPLAY"):
        run = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
        for path in sorted(glob.glob(os.path.join(run, "wayland-*"))):
            try:
                if stat.S_ISSOCK(os.stat(path).st_mode):
                    os.environ["WAYLAND_DISPLAY"] = os.path.basename(path)
                    break
            except OSError:
                pass
    return bool(os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))
