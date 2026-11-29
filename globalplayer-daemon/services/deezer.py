#X-Seti - Nov 2026 - GlobalPlayer - Deezer service plugin
"""
Deezer service.

Default ("web" mode): Global Player hosts deezer.com's own web player in a small
window of its own (webplayer.py, needs python-pyqt6-webengine).
  * "Sign In" opens that window straight on Deezer's login page - no Deezer app,
    no external browser. The login is remembered in
    ~/.local/share/globalplayer/web/deezer.
  * Closing the window only hides it; playback carries on.
  * Play / pause / next / previous / volume / now-playing / cover art are driven
    directly from the widget.

"mpris" mode (fallback, or set "mode": "mpris"): control a separately running
Deezer desktop client or deezer.com browser tab over MPRIS.

Browsing uses Deezer's public API (no sign-in): top chart playlists, plus your own
public playlists if you set your numeric user id:
    "services": {"deezer": {"user_id": "123456789"}}
(Your id is the number in https://www.deezer.com/profile/<id>.)
Deezer is not issuing new API keys to individual developers, which is why sign-in
goes through the web player rather than OAuth.
"""
from .base import MprisServicePlugin
from .webclient import WebPlayerClient, webengine_available

API = "https://api.deezer.com"
WEB_URL = "https://www.deezer.com/"
LOGIN_URL = "https://www.deezer.com/login"
# config.json "services": {"deezer": {...}} keys passed to the player window (see webplayer.py)
WINDOW_OPTIONS = ("theme", "customCss", "disableAnimations", "disableHardwareAcceleration", "devtools")


class DeezerService(MprisServicePlugin):
    id = "deezer"
    name = "Deezer"
    icon = "deezer"
    description = "Play Deezer inside Global Player (signs in on deezer.com)"
    mpris_names = ("deezer", "deezer-desktop", "dev.aunetx.deezer")
    url_matches = ("deezer.com",)
    launch_commands = (["deezer-desktop"], ["deezer"])
    flatpak_ids = ("dev.aunetx.deezer",)
    web_url = WEB_URL

    def __init__(self, ctx):
        super().__init__(ctx)
        self.web = WebPlayerClient("deezer", "Deezer", WEB_URL, icon="deezer",
                                   login_cookie="arl", cookie_domain="deezer.com", log=ctx.log,
                                   options=lambda: {k: self.cfg[k] for k in WINDOW_OPTIONS
                                                    if k in self.cfg})
        self._web_mode = None

    @property
    def cfg(self):
        return self.ctx.plugin_cfg(self.id)

    def web_mode(self):
        if self._web_mode is None:
            want = (self.cfg.get("mode") or "web").lower()
            self._web_mode = want == "web" and webengine_available()
            if want == "web" and not self._web_mode:
                self.ctx.log("Deezer: python-pyqt6-webengine missing - using MPRIS mode")
        return self._web_mode

    # ---- sign-in state (remembered so the widget knows before the window starts) ----
    def _remember_login(self, logged_in):
        if bool(self.cfg.get("signedIn")) != bool(logged_in):
            self.cfg["signedIn"] = bool(logged_in)
            self.ctx.save_cfg()

    def is_signed_in(self):
        return self.web_mode() and bool(self.cfg.get("signedIn"))

    @property
    def can_sign_in(self):
        return self.web_mode()

    def hint(self):
        if self.web_mode() and not self.is_signed_in():
            return "Press Sign In to log in to Deezer"
        if not self.cfg.get("user_id"):
            return "Showing Deezer charts - set services.deezer.user_id for your playlists"
        return ""

    # ---- discovery / lifecycle ----
    def is_available(self):
        return True if self.web_mode() else super().is_available()

    def is_running(self):
        return self.web.running() if self.web_mode() else super().is_running()

    def activate(self):
        if not self.web_mode():
            return super().activate()
        # Start hidden so the controls work straight away once signed in
        if self.is_signed_in():
            self.web.start(show=False)

    def deactivate(self):
        if not self.web_mode():
            return super().deactivate()
        if self.web.running():
            self.web.request({"cmd": "pause"})

    def sign_in(self):
        if not self.web_mode():
            return "Install python-pyqt6-webengine to sign in from Global Player"
        url = None if self.is_signed_in() else LOGIN_URL
        if self.web.running():
            self.web.request({"cmd": "show", "url": url} if url else {"cmd": "show"})
        elif not self.web.start(show=True, url=url or WEB_URL):
            return "Could not open the Deezer window - see ~/.cache/globalplayer/webplayer-deezer.log"
        return "Deezer window opened - sign in there" if url else "Deezer window opened"

    # ---- integration with the daemon's own MPRIS player / Raise ----
    def wants_global_mpris(self):
        """Deezer inside Global Player has no MPRIS of its own, so the daemon publishes it
        (media keys, Plasma media controls). In MPRIS mode the Deezer app/tab does that."""
        return self.web_mode()

    def raise_window(self):
        if self.web_mode():
            self.sign_in()
        return self.web_mode()

    # ---- playback ----
    def status(self):
        if not self.web_mode():
            return super().status()
        empty = {"state": "Stopped", "artist": "", "title": "", "album": "", "artworkPath": "",
                 "running": False}
        if not self.web.running():
            return empty
        st = self.web.request({"cmd": "status"}, timeout=1.5)
        if not st:
            return dict(empty, running=True)
        if "loggedIn" in st:
            self._remember_login(st["loggedIn"])
        return {
            "state": "Playing" if st.get("playing") else ("Paused" if st.get("title") else "Stopped"),
            "artist": st.get("artist", ""),
            "title": st.get("title", ""),
            "album": st.get("album", ""),
            "artworkPath": self.ctx.cache_artwork(st.get("art", "")),
            "running": True,
        }

    def command(self, cmd):
        if not self.web_mode():
            return super().command(cmd)
        if cmd in ("play", "toggle") and not self.is_signed_in():
            self.sign_in()                       # show the window on the login page
            return
        if not self.web.running():
            if cmd not in ("play", "toggle"):
                return
            self.web.start(show=False)
        if cmd in ("play", "toggle"):
            st = self.web.request({"cmd": "status"}, timeout=1.5) or {}
            if not st.get("songId") and not st.get("playing"):
                # Nothing loaded in Deezer's player yet: start the last chosen playlist
                # (or the first one in the list) instead of a no-op Play
                item = self.cfg.get("lastItem")
                if not item:
                    items = self.list_items()
                    item = items[0]["id"] if items else ""
                if item:
                    self.play_item(item)
                    return
        self.web.request({"cmd": cmd})

    def set_volume(self, percent):
        if not self.web_mode():
            return super().set_volume(percent)
        if self.web.running():
            self.web.request({"cmd": "volume", "value": int(percent)})

    # ---- browsing ----
    def _get(self, path):
        data = self.ctx.http_get_json(API + path)
        if not data or (isinstance(data, dict) and data.get("error")):
            return []
        return data.get("data") or []

    def list_items(self):
        items = []
        uid = str(self.cfg.get("user_id") or "").strip()
        if uid:
            for pl in self._get(f"/user/{uid}/playlists?limit=100"):
                items.append({"id": f"playlist:{pl.get('id')}", "title": pl.get("title", ""),
                              "subtitle": f"{pl.get('nb_tracks', '')} tracks · My playlists"})
        for pl in self._get("/chart/0/playlists?limit=25"):
            items.append({"id": f"playlist:{pl.get('id')}", "title": pl.get("title", ""),
                          "subtitle": f"{pl.get('nb_tracks', '')} tracks · Charts"})
        return items

    def play_item(self, item_id):
        if ":" not in item_id:
            return
        kind, ident = item_id.split(":", 1)
        web = f"https://www.deezer.com/{kind}/{ident}"
        if not self.web_mode():
            # deezer:// links go to the desktop client when it advertises the scheme over MPRIS
            self.open_uri(f"deezer://www.deezer.com/{kind}/{ident}", web_fallback=web)
            return
        if not self.is_signed_in():
            self.sign_in()
            return
        if self.cfg.get("lastItem") != item_id:
            self.cfg["lastItem"] = item_id
            self.ctx.save_cfg()
        if self.web.start(show=False):
            self.web.request({"cmd": "playContext", "kind": kind, "id": ident,
                              "firstTrack": self._first_track(kind, ident)}, timeout=3)

    def _first_track(self, kind, ident):
        """First track id of a playlist/album (public API) - fallback if Deezer won't
        start the whole list."""
        if kind == "track":
            return ident
        tracks = self._get(f"/{kind}/{ident}/tracks?limit=1")
        return str(tracks[0].get("id", "")) if tracks else ""


PLUGIN_CLASS = DeezerService
