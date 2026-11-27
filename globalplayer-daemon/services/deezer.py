#X-Seti - Nov 2026 - GlobalPlayer - Deezer service plugin
"""
Deezer service.

Playback control and now-playing come from MPRIS: the unofficial Linux
desktop client (deezer-desktop / dev.aunetx.deezer flatpak) or the
deezer.com web player in a browser (via plasma-browser-integration).

Browsing uses Deezer's public API (no sign-in): top chart playlists, plus
your own public playlists if you set your numeric user id:
    "services": {"deezer": {"user_id": "123456789"}}
(Your id is the number in https://www.deezer.com/profile/<id>.)

Deezer has no official playback API for third parties, so choosing a
playlist opens it in the Deezer app/web player; transport and now-playing
are then driven over MPRIS.
"""
from .base import MprisServicePlugin

API = "https://api.deezer.com"


class DeezerService(MprisServicePlugin):
    id = "deezer"
    name = "Deezer"
    icon = "deezer"
    description = "Control Deezer (desktop client or deezer.com web player)"
    mpris_names = ("deezer", "deezer-desktop", "dev.aunetx.deezer")
    url_matches = ("deezer.com",)
    launch_commands = (["deezer-desktop"], ["deezer"])
    flatpak_ids = ("dev.aunetx.deezer",)
    web_url = "https://www.deezer.com/"

    @property
    def cfg(self):
        return self.ctx.plugin_cfg(self.id)

    def hint(self):
        if not self.cfg.get("user_id"):
            return "Showing Deezer charts - set services.deezer.user_id for your playlists"
        return ""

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
        # deezer:// links go to the desktop client when it advertises the scheme over MPRIS
        self.open_uri(f"deezer://www.deezer.com/{kind}/{ident}", web_fallback=web)


PLUGIN_CLASS = DeezerService
