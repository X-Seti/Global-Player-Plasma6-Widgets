#X-Seti - Nov 2026 - GlobalPlayer - service plugin base classes
"""
Service plugins let Global Player drive other music services alongside the
built-in Global radio stations.

A plugin is a Python module that defines PLUGIN_CLASS, a subclass of
ServicePlugin. Built-in plugins live in this package; user plugins can be
dropped into ~/.config/globalplayer/services/*.py and are loaded at daemon
start-up.

Every plugin receives a ServiceContext with shared helpers (D-Bus session
bus, config, secret storage, HTTP, artwork cache, logging).
"""
import os, time, hashlib, shutil, subprocess

from .mpris import find_player, MprisPlayer
from .desktop import refresh_env


class ServiceContext:
    def __init__(self, bus, cfg, save_cfg, secret_read, secret_store,
                 http_get_json, http_get_binary, artwork_dir, log):
        self.bus = bus
        self.cfg = cfg
        self.save_cfg = save_cfg
        self.secret_read = secret_read
        self.secret_store = secret_store
        self.http_get_json = http_get_json
        self.http_get_binary = http_get_binary
        self.artwork_dir = artwork_dir
        self.log = log

    def plugin_cfg(self, plugin_id):
        """Per-plugin settings dict stored in config.json under "services": {id: {...}}."""
        return self.cfg.setdefault("services", {}).setdefault(plugin_id, {})

    def cache_artwork(self, url):
        """Return a local path for an artwork URL (downloads http(s) URLs once)."""
        if not url:
            return ""
        if url.startswith("file://"):
            return url[7:]
        if url.startswith("/"):
            return url
        if not url.startswith("http"):
            return ""
        path = os.path.join(self.artwork_dir, hashlib.sha1(url.encode()).hexdigest() + ".jpg")
        if os.path.exists(path):
            return path
        blob = self.http_get_binary(url)
        if blob:
            tmp = f"{path}.{os.getpid()}.{id(blob)}.tmp"
            with open(tmp, "wb") as f:
                f.write(blob)
            os.replace(tmp, path)
            return path
        return ""


class ServicePlugin:
    """Base class. Override what the service supports."""
    id = "base"
    name = "Base"
    icon = "audio-x-generic"
    description = ""
    can_sign_in = False
    has_video = False        # widget shows a wide thumbnail that pops the video out ("popout:")
    can_search = False       # widget shows a search / link box, sent as play_item("text:...")

    def __init__(self, ctx):
        self.ctx = ctx

    # -- discovery --
    def is_available(self):
        """Client installed (or reachable some other way)."""
        return False

    def is_running(self):
        return False

    def info(self):
        return {
            "id": self.id, "name": self.name, "icon": self.icon,
            "description": self.description,
            "available": bool(self.is_available()),
            "running": bool(self.is_running()),
            "canSignIn": self.can_sign_in,
            "canSearch": self.can_search,
            "video": self.has_video,
            "signedIn": bool(self.is_signed_in()),
            "hint": self.hint(),
        }

    def hint(self):
        return ""

    def is_signed_in(self):
        return False

    # -- lifecycle --
    def activate(self):
        """Called when the user selects this service in the widget."""

    def deactivate(self):
        """Called when the user switches away. Default: pause playback."""
        try:
            if self.status().get("state") == "Playing":
                self.command("pause")
        except Exception:
            pass

    # -- playback --
    def status(self):
        return {"state": "Stopped", "artist": "", "title": "", "album": "", "artworkPath": ""}

    def command(self, cmd):
        """cmd: play | pause | toggle | stop | next | previous"""

    def set_volume(self, percent):
        """0..100"""

    def wants_global_mpris(self):
        """True if the daemon's own MPRIS player (org.mpris.MediaPlayer2.globalplayer) should
        represent this service. False for services whose own app already exposes MPRIS."""
        return False

    def raise_window(self):
        """Bring the service's window to the front (MPRIS Raise). Return True if handled."""
        return False

    def list_items(self):
        """Browsable items: [{"id": str, "title": str, "subtitle": str}]"""
        return []

    def play_item(self, item_id):
        pass

    def sign_in(self):
        """Start an interactive sign-in (non-blocking). Returns a status message."""
        return "Sign-in not supported"


class MprisServicePlugin(ServicePlugin):
    """A service whose desktop client (or browser tab) is controlled over MPRIS."""
    mpris_names = ()        # bus-name suffixes after org.mpris.MediaPlayer2.
    url_matches = ()        # match browser players (plasma-browser-integration) by xesam:url
    launch_commands = ()    # list of argv lists, first one found on PATH is used
    flatpak_ids = ()
    web_url = ""

    def __init__(self, ctx):
        super().__init__(ctx)
        self._installed = None
        self._web_opened = 0.0     # when launch() last opened the web player

    def player(self):
        return find_player(self.ctx.bus, self.mpris_names, self.url_matches)

    def _launch_cmd(self):
        for cmd in self.launch_commands:
            if shutil.which(cmd[0]):
                return list(cmd)
        if shutil.which("flatpak"):
            for app in self.flatpak_ids:
                try:
                    p = subprocess.run(["flatpak", "info", app], capture_output=True, timeout=5)
                    if p.returncode == 0:
                        return ["flatpak", "run", app]
                except Exception:
                    pass
        return None

    def is_available(self):
        if self._installed is None:
            self._installed = self._launch_cmd() is not None
        return self._installed or bool(self.web_url) or self.is_running()

    def is_running(self):
        return self.player() is not None

    def launch(self):
        cmd = self._launch_cmd()
        refresh_env()
        try:
            if cmd:
                subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 start_new_session=True)
                self.ctx.log(f"{self.name}: launched {' '.join(cmd)}")
                return True
            if self.web_url:
                if time.time() - self._web_opened < 20:
                    return True            # just opened: not another tab
                self._web_opened = time.time()
                subprocess.Popen(["xdg-open", self.web_url], stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, start_new_session=True)
                self.ctx.log(f"{self.name}: opened {self.web_url}")
                return True
        except Exception as e:
            self.ctx.log(f"{self.name}: launch failed: {e}")
        return False

    def activate(self):
        if not self.is_running():
            self.launch()

    def status(self):
        p = self.player()
        if not p:
            return {"state": "Stopped", "artist": "", "title": "", "album": "",
                    "artworkPath": "", "running": False}
        md = p.metadata()
        artists = md.get("xesam:artist") or []
        if isinstance(artists, (list, tuple)):
            artist = ", ".join(str(a) for a in artists)
        else:
            artist = str(artists)
        return {
            "state": p.playback_status(),
            "artist": artist,
            "title": str(md.get("xesam:title") or ""),
            "album": str(md.get("xesam:album") or ""),
            "artworkPath": self.ctx.cache_artwork(str(md.get("mpris:artUrl") or "")),
            "running": True,
        }

    def command(self, cmd):
        p = self.player()
        if not p:
            if cmd in ("play", "toggle"):
                self.launch()
            return
        method = {
            "play": "Play", "pause": "Pause", "toggle": "PlayPause", "stop": "Stop",
            "next": "Next", "previous": "Previous",
        }.get(cmd)
        if method:
            p.call(method)

    def set_volume(self, percent):
        p = self.player()
        if p:
            p.set_volume(max(0, min(100, int(percent))) / 100.0)

    def open_uri(self, uri, web_fallback=""):
        """Open a URI in the running client if it accepts the scheme, else in the browser/app."""
        p = self.player()
        scheme = uri.split(":", 1)[0]
        if p and scheme in p.supported_uri_schemes():
            if p.call("OpenUri", uri):
                return True
        target = web_fallback or uri
        refresh_env()
        try:
            subprocess.Popen(["xdg-open", target], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
            return True
        except Exception as e:
            self.ctx.log(f"{self.name}: xdg-open {target} failed: {e}")
            return False
