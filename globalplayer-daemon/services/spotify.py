#X-Seti - Nov 2026 - GlobalPlayer - Spotify service plugin
"""
Spotify service.

Playback control and now-playing come from MPRIS, so it works with the
official Spotify client, spotifyd, ncspot, spotify-player, psst, or the
open.spotify.com web player in a browser (via plasma-browser-integration).

Playlists (optional) use the Spotify Web API with your own app's Client ID:
  1. Create an app at https://developer.spotify.com/dashboard
  2. Add redirect URI  http://127.0.0.1:8898/callback
  3. Put the Client ID in ~/.config/globalplayer/config.json:
        "services": {"spotify": {"client_id": "YOUR_ID"}}
  4. Press "Sign In" in the widget while Spotify is selected.
Uses Authorization Code + PKCE, so no client secret is stored.
"""
import os, json, time, base64, hashlib, secrets, threading, subprocess, urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer

from .base import MprisServicePlugin
from .desktop import refresh_env
from .mpris import find_browser_music

LOGIN_URL = "https://accounts.spotify.com/login?continue=https%3A%2F%2Fopen.spotify.com%2F"
AUTH_URL = "https://accounts.spotify.com/authorize"
TOKEN_URL = "https://accounts.spotify.com/api/token"
API = "https://api.spotify.com/v1"
SCOPES = ("playlist-read-private playlist-read-collaborative user-library-read "
          "user-read-playback-state user-modify-playback-state")
DEFAULT_PORT = 8898


class SpotifyService(MprisServicePlugin):
    id = "spotify"
    name = "Spotify"
    icon = "spotify-client"
    description = "Control Spotify (desktop client, spotifyd, ncspot or web player)"
    can_sign_in = True
    mpris_names = ("spotify", "spotifyd", "ncspot", "spotify_player", "psst")
    url_matches = ("open.spotify.com",)
    launch_commands = (["spotify"], ["spotify-launcher"], ["ncspot"])
    flatpak_ids = ("com.spotify.Client",)
    web_url = "https://open.spotify.com/"

    def __init__(self, ctx):
        super().__init__(ctx)
        self._access = ""
        self._access_exp = 0.0
        self._signin_thread = None

    def _has_app(self):
        """A Spotify client is installed (looked up once: player() runs every 2 s)."""
        if self._installed is None:
            self._installed = self._launch_cmd() is not None
        return self._installed

    def player(self):
        # The web player in Brave, Chrome or Firefox without plasma-browser-integration gives no
        # address to match, so take the browser that is playing music
        p = super().player()
        if p is None and not self._has_app():
            p = find_browser_music(self.ctx.bus)
        return p

    # ---- config / tokens ---------------------------------------------------
    @property
    def cfg(self):
        return self.ctx.plugin_cfg(self.id)

    def client_id(self):
        return (self.cfg.get("client_id") or "").strip()

    def redirect_uri(self):
        return f"http://127.0.0.1:{int(self.cfg.get('redirect_port', DEFAULT_PORT))}/callback"

    def _refresh_token(self):
        return self.ctx.secret_read("spotify_refresh_token")

    def is_signed_in(self):
        return bool(self.client_id() and self._refresh_token())

    def hint(self):
        if not self.is_running() and not self._has_app():
            return ("Spotify plays in your browser. Press Sign In to open it, start a song there, "
                    "then these buttons control it")
        if not self.client_id():
            return "Add a Spotify client_id to config.json to list playlists"
        if not self._refresh_token():
            return "Press Sign In to list your playlists"
        return ""

    def _token(self):
        if self._access and time.time() < self._access_exp - 30:
            return self._access
        rt = self._refresh_token()
        if not (rt and self.client_id()):
            return ""
        data = self._post_token({"grant_type": "refresh_token", "refresh_token": rt,
                                 "client_id": self.client_id()})
        return data and self._accept_token(data) or ""

    def _accept_token(self, data):
        self._access = data.get("access_token", "")
        self._access_exp = time.time() + int(data.get("expires_in", 3600))
        if data.get("refresh_token"):
            self.ctx.secret_store("spotify_refresh_token", data["refresh_token"])
        return self._access

    def _post_token(self, form):
        try:
            import requests
            r = requests.post(TOKEN_URL, data=form, timeout=10)
            if r.status_code == 200:
                return r.json()
            self.ctx.log(f"Spotify token error {r.status_code}: {r.text[:200]}")
        except Exception as e:
            self.ctx.log(f"Spotify token request failed: {e}")
        return None

    def _api(self, method, path, body=None):
        tok = self._token()
        if not tok:
            return None
        try:
            import requests
            r = requests.request(method, API + path, json=body, timeout=10,
                                 headers={"Authorization": "Bearer " + tok})
            if r.status_code in (200, 201):
                return r.json() if r.content else {}
            if r.status_code == 204:
                return {}
            self.ctx.log(f"Spotify API {method} {path} -> {r.status_code}: {r.text[:200]}")
        except Exception as e:
            self.ctx.log(f"Spotify API {method} {path} failed: {e}")
        return None

    # ---- browsing ----------------------------------------------------------
    def list_items(self):
        if not self.is_signed_in():
            return []
        items = []
        path = "/me/playlists?limit=50"
        while path and len(items) < 200:
            data = self._api("GET", path)
            if not data:
                break
            for pl in data.get("items") or []:
                if not pl:
                    continue
                total = (pl.get("tracks") or pl.get("items") or {}).get("total", "")
                owner = (pl.get("owner") or {}).get("display_name", "")
                sub = f"{total} tracks" if total != "" else ""
                if owner:
                    sub = (sub + " · " if sub else "") + owner
                items.append({"id": pl.get("uri", ""), "title": pl.get("name", ""), "subtitle": sub})
            nxt = data.get("next")
            path = nxt[len(API):] if nxt and nxt.startswith(API) else None
        return items

    def play_item(self, item_id):
        if not item_id:
            return
        # 1) official client accepts spotify: URIs over MPRIS OpenUri
        p = self.player()
        if p and "spotify" in p.supported_uri_schemes():
            if p.call("OpenUri", item_id):
                return
        # 2) Web API (Premium) – start the context on the active Connect device
        if self.is_signed_in():
            if self._api("PUT", "/me/player/play", {"context_uri": item_id}) is not None:
                return
        # 3) fall back to opening it (desktop client registers spotify: scheme)
        kind_id = item_id.split(":")[-2:]
        web = f"https://open.spotify.com/{kind_id[0]}/{kind_id[1]}" if len(kind_id) == 2 else self.web_url
        self.open_uri(item_id, web_fallback=web)

    # ---- sign in (PKCE) ----------------------------------------------------
    def sign_in(self):
        if not self.client_id():
            # Listing playlists needs a developer Client ID (see the top of this file); playing doesn't
            self.open_uri(LOGIN_URL)
            return "Spotify opened in your browser - sign in there, then start a song"
        if self._signin_thread and self._signin_thread.is_alive():
            return "Sign-in already in progress"
        self._signin_thread = threading.Thread(target=self._sign_in_flow, daemon=True)
        self._signin_thread.start()
        return "Opening browser for Spotify sign-in"

    def _sign_in_flow(self):
        verifier = secrets.token_urlsafe(64)[:96]
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        state = secrets.token_urlsafe(16)
        result = {}

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                if q.get("state", [""])[0] == state:
                    result["code"] = q.get("code", [""])[0]
                    result["error"] = q.get("error", [""])[0]
                ok = bool(result.get("code"))
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                msg = "Global Player is signed in to Spotify. You can close this tab." if ok \
                    else "Spotify sign-in failed or was cancelled."
                self.wfile.write(f"<html><body style='font-family:sans-serif'><h3>{msg}</h3></body></html>".encode())

        port = int(self.cfg.get("redirect_port", DEFAULT_PORT))
        try:
            srv = HTTPServer(("127.0.0.1", port), Handler)
        except OSError as e:
            self.ctx.log(f"Spotify sign-in: cannot listen on 127.0.0.1:{port}: {e}")
            return
        srv.timeout = 1
        url = AUTH_URL + "?" + urllib.parse.urlencode({
            "client_id": self.client_id(), "response_type": "code",
            "redirect_uri": self.redirect_uri(), "scope": SCOPES, "state": state,
            "code_challenge_method": "S256", "code_challenge": challenge,
        })
        refresh_env()
        subprocess.Popen(["xdg-open", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
        deadline = time.time() + 300
        try:
            while time.time() < deadline and "code" not in result and "error" not in result:
                srv.handle_request()
        finally:
            srv.server_close()
        if not result.get("code"):
            self.ctx.log(f"Spotify sign-in not completed: {result.get('error') or 'timeout'}")
            return
        data = self._post_token({"grant_type": "authorization_code", "code": result["code"],
                                 "redirect_uri": self.redirect_uri(), "client_id": self.client_id(),
                                 "code_verifier": verifier})
        if data and self._accept_token(data):
            self.ctx.log("Spotify sign-in success")


PLUGIN_CLASS = SpotifyService
