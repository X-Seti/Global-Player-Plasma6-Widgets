#X-Seti - Nov 2026 - GlobalPlayer - minimal MPRIS client
import dbus

PREFIX = "org.mpris.MediaPlayer2."
ROOT_IFACE = "org.mpris.MediaPlayer2"
PLAYER_IFACE = "org.mpris.MediaPlayer2.Player"
PROPS_IFACE = "org.freedesktop.DBus.Properties"
PATH = "/org/mpris/MediaPlayer2"
TIMEOUT = 1.0
# Global Player's own MPRIS player (mpris_server.py). Never query it from here: the daemon
# would make a blocking call to itself and hang.
OWN_NAME = PREFIX + "globalplayer"


def _plain(v):
    """dbus types -> plain python."""
    if isinstance(v, (dbus.String, dbus.ObjectPath)):
        return str(v)
    if isinstance(v, dbus.Boolean):
        return bool(v)
    if isinstance(v, (dbus.Int16, dbus.Int32, dbus.Int64, dbus.UInt16, dbus.UInt32,
                      dbus.UInt64, dbus.Byte)):
        return int(v)
    if isinstance(v, dbus.Double):
        return float(v)
    if isinstance(v, (dbus.Array, list, tuple)):
        return [_plain(x) for x in v]
    if isinstance(v, (dbus.Dictionary, dict)):
        return {str(k): _plain(x) for k, x in v.items()}
    return v


class MprisPlayer:
    def __init__(self, bus, name):
        self.bus = bus
        self.name = name
        self._obj = bus.get_object(name, PATH, introspect=False)

    def _get(self, iface, prop, default=None):
        try:
            return _plain(self._obj.Get(iface, prop, dbus_interface=PROPS_IFACE, timeout=TIMEOUT))
        except Exception:
            return default

    def metadata(self):
        return self._get(PLAYER_IFACE, "Metadata", {}) or {}

    def playback_status(self):
        return self._get(PLAYER_IFACE, "PlaybackStatus", "Stopped") or "Stopped"

    def supported_uri_schemes(self):
        return self._get(ROOT_IFACE, "SupportedUriSchemes", []) or []

    def identity(self):
        return self._get(ROOT_IFACE, "Identity", "") or ""

    def set_volume(self, vol01):
        try:
            self._obj.Set(PLAYER_IFACE, "Volume", dbus.Double(float(vol01)),
                          dbus_interface=PROPS_IFACE, timeout=TIMEOUT)
            return True
        except Exception:
            return False

    def call(self, method, *args):
        try:
            getattr(self._obj, method)(*args, dbus_interface=PLAYER_IFACE, timeout=TIMEOUT)
            return True
        except Exception:
            return False


def list_players(bus):
    try:
        names = bus.list_names()
    except Exception:
        return []
    return sorted(str(n) for n in names
                  if str(n).startswith(PREFIX) and not str(n).startswith(OWN_NAME))


# Chromium-family browsers and Firefox publish what a tab plays, but not the tab's address
BROWSERS = ("brave", "chromium", "chrome", "vivaldi", "opera", "msedge", "edge", "firefox", "librewolf")


def _is_own_window(bus, name):
    """Global Player's own web window (Deezer) also shows up as a Chromium player."""
    try:
        pid = int(bus.call_blocking("org.freedesktop.DBus", "/org/freedesktop/DBus",
                                    "org.freedesktop.DBus", "GetConnectionUnixProcessID",
                                    "s", (name,), timeout=TIMEOUT))
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            return b"webplayer.py" in f.read()
    except Exception:
        return False


def find_browser_music(bus):
    """A browser playing something with an album name (music, not an ordinary video)."""
    for full in list_players(bus):
        if full[len(PREFIX):].lower().startswith(BROWSERS) and not _is_own_window(bus, full):
            p = MprisPlayer(bus, full)
            if p.metadata().get("xesam:album"):
                return p
    return None


def find_player(bus, names=(), url_matches=()):
    """Find a running player whose bus name matches one of `names`
    (suffix after org.mpris.MediaPlayer2., case-insensitive prefix match), or whose
    current track URL contains one of `url_matches` (browser tabs exposed by
    plasma-browser-integration). Prefers a player that is currently Playing."""
    wanted = [n.lower() for n in names]
    hits = []
    for full in list_players(bus):
        suffix = full[len(PREFIX):].lower()
        try:
            if any(suffix == w or suffix.startswith(w + ".") or suffix.startswith(w + "_")
                   or suffix.startswith(w + "-") for w in wanted):
                hits.append(MprisPlayer(bus, full))
                continue
            if url_matches:
                p = MprisPlayer(bus, full)
                url = str(p.metadata().get("xesam:url") or "")
                if any(m in url for m in url_matches):
                    hits.append(p)
        except Exception:
            continue
    if not hits:
        return None
    for p in hits:
        if p.playback_status() == "Playing":
            return p
    return hits[0]
