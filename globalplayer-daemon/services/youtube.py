#X-Seti - Dec 2026 - GlobalPlayer - YouTube service plugin
"""
YouTube service.

YouTube's own site runs in a Global Player window (webplayer.py, needs PyQt6 WebEngine), so
everything on it works as it does in a browser. Closing the window only hides it: the sound
carries on, at the lowest picture quality to save work.

No account is needed. Google usually refuses to sign in inside other programs' windows ("this
browser or app may not be secure"), so subscriptions and private playlists aren't available;
save the channels and playlists you want in the widget instead.

From the widget:
  * type words in the box     -> YouTube's search page opens in the window
  * paste a YouTube link      -> it plays (video, playlist) or opens (channel)
  * Save                      -> keeps the link, or what's playing, in the list
Saved channels list their newest videos (YouTube's public feeds, no API key).

Saved links are in config.json: "services": {"youtube": {"saved": [{"url": .., "title": ..}]}}
"""
import re, time, urllib.parse
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

from .base import ServicePlugin
from .webclient import WebPlayerClient, webengine_available

SITE = "https://www.youtube.com"
FEED = SITE + "/feeds/videos.xml?"
HOSTS = ("youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com",
         "youtube-nocookie.com", "www.youtube-nocookie.com")
NEWEST = 5                 # videos listed per saved channel
FEED_AGE = 900             # seconds a feed is kept
WINDOW_OPTIONS = ("theme", "customCss", "disableAnimations", "disableHardwareAcceleration", "devtools")
NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}


def parse_link(text):
    """YouTube link -> (kind, id): video, playlist, channel or page. None if it isn't one."""
    text = (text or "").strip()
    if not re.match(r"https?://", text, re.I):
        if not re.match(r"(www\.|m\.|music\.)?(youtube\.com|youtu\.be)/", text, re.I):
            return None
        text = "https://" + text
    u = urllib.parse.urlparse(text)
    host = (u.hostname or "").lower()
    q = urllib.parse.parse_qs(u.query)
    # the widget passes saved addresses through a shell command: only plain characters may remain
    path = urllib.parse.quote(u.path, safe="/@%-_.~")
    query = urllib.parse.quote(u.query, safe="=&%-_.~+")
    parts = [p for p in path.split("/") if p]
    video = lambda v: re.fullmatch(r"[\w-]{11}", v or "")
    if host == "youtu.be":
        return ("video", parts[0]) if parts and video(parts[0]) else None
    if host not in HOSTS:
        return None
    if parts[:1] == ["watch"] and video(q.get("v", [""])[0]):
        return "video", q["v"][0]
    if parts[:1] == ["playlist"] and re.fullmatch(r"[\w-]{10,}", q.get("list", [""])[0]):
        return "playlist", q["list"][0]
    if len(parts) > 1 and parts[0] in ("shorts", "live", "embed") and video(parts[1]):
        return "video", parts[1]
    if len(parts) > 1 and parts[0] == "channel" and re.fullmatch(r"UC[\w-]{22}", parts[1]):
        return "channel", parts[1]
    if parts and (parts[0].startswith("@") or parts[0] in ("c", "user")):
        return "page", "/" + "/".join(parts[:1] if parts[0].startswith("@") else parts[:2])
    return "page", path + ("?" + query if query else "")


def link_url(kind, ident):
    return {"video": f"{SITE}/watch?v={ident}", "playlist": f"{SITE}/playlist?list={ident}",
            "channel": f"{SITE}/channel/{ident}/videos"}.get(kind, SITE + ident)


class YouTubeService(ServicePlugin):
    id = "youtube"
    name = "YouTube"
    icon = "youtube"
    description = "Play YouTube inside Global Player (no account needed)"
    can_sign_in = True          # the button that shows the window
    can_search = True
    has_video = True

    ##Methods list - cfg, hint, info parts, activate, deactivate, sign_in, raise_window, status,
    # command, set_volume, list_items, play_item, _open, _save, _remove, _feed, _channel_id, _title

    def __init__(self, ctx):
        super().__init__(ctx)
        self.web = WebPlayerClient("youtube", "YouTube", SITE + "/", icon="youtube",
                                   login_cookie="LOGIN_INFO", cookie_domain="youtube.com", log=ctx.log,
                                   options=lambda: {k: self.cfg[k] for k in WINDOW_OPTIONS
                                                    if k in self.cfg})
        self._feeds = {}
        self._asked = False        # window already shown for a question from YouTube

    @property
    def cfg(self):
        return self.ctx.plugin_cfg(self.id)

    def saved(self):
        return [s for s in self.cfg.get("saved") or [] if isinstance(s, dict) and s.get("url")]

    # ---- state ----
    def is_available(self):
        return webengine_available()

    def is_running(self):
        return self.web.running()

    def is_signed_in(self):
        return True                # nothing to sign in to: the button reads "Show YouTube"

    def hint(self):
        if not webengine_available():
            return "Install PyQt6 WebEngine (python-pyqt6-webengine) to use YouTube"
        if not self.saved():
            return "Search above, or paste a link; Save keeps videos, playlists and channels here"
        return ""

    def deactivate(self):
        if self.web.running():
            self.web.request({"cmd": "pause"})

    def sign_in(self):
        if not webengine_available():
            return self.hint()
        return "" if self.web.start(show=True) else \
            "Could not open the YouTube window - see ~/.cache/globalplayer/webplayer-youtube.log"

    def wants_global_mpris(self):
        return True

    def raise_window(self):
        self.sign_in()
        return True

    # ---- playback ----
    def status(self):
        st = self.web.request({"cmd": "status"}, timeout=1.5) if self.web.running() else None
        if not st:
            return {"state": "Stopped", "artist": "", "title": "", "album": "", "artworkPath": "",
                    "running": self.web.running()}
        # cookie question or "confirm you're not a bot": only the person can answer that
        if st.get("attention"):
            if not self._asked and (st.get("mini") or not st.get("visible")):   # full page
                self.web.request({"cmd": "show"})
            self._asked = True
        else:
            self._asked = False
        return {
            "state": "Playing" if st.get("playing") else ("Paused" if st.get("title") else "Stopped"),
            "artist": st.get("artist", ""), "title": st.get("title", ""), "album": "",
            "artworkPath": self.ctx.cache_artwork(st.get("art", "")), "running": True,
        }

    def command(self, cmd):
        if cmd in ("play", "toggle"):
            st = self.web.request({"cmd": "status"}, timeout=1.5) if self.web.running() else None
            if not (st and st.get("songId")):          # nothing loaded: the last one, or the site
                last = self.cfg.get("last")
                self._open(last) if last else self.sign_in()
                return
        if self.web.running():
            self.web.request({"cmd": cmd})

    def set_volume(self, percent):
        if self.web.running():
            self.web.request({"cmd": "volume", "value": int(percent)})

    def _open(self, url, show=False, remember=True):
        if remember and self.cfg.get("last") != url:
            self.cfg["last"] = url
            self.ctx.save_cfg()
        if self.web.running():
            self.web.request({"cmd": "open", "url": url})
            if show:
                self.web.request({"cmd": "show"})
        else:
            self.web.start(show=show, url=url)

    # ---- list ----
    def list_items(self):
        saved = self.saved()
        links = [(s, parse_link(s["url"])) for s in saved]
        feeds = [f"channel_id={l[1]}" for s, l in links if l and l[0] == "channel"]
        if feeds:
            with ThreadPoolExecutor(max_workers=6) as ex:
                list(ex.map(self._feed, feeds))
        items = []
        for s, l in links:
            if not l:
                continue
            kind = {"video": "Video", "playlist": "Playlist", "channel": "Channel"}.get(l[0], "Page")
            items.append({"id": "saved:" + s["url"], "title": s.get("title") or s["url"],
                          "subtitle": f"{kind} · saved", "saved": True})
            if l[0] == "channel":
                for vid, title, day in self._feed(f"channel_id={l[1]}")[:NEWEST]:
                    items.append({"id": "video:" + vid, "title": "    " + title,
                                  "subtitle": f"      {day}"})
        return items

    def play_item(self, item_id):
        """video:ID | saved:URL | text:ENCODED (words or a link) | save:ENCODED | remove:URL | popout:"""
        kind, _, value = item_id.partition(":")
        if kind == "popout":
            if not self.web.running() and not self.web.start(url=self.cfg.get("last")):
                return
            self.web.request({"cmd": "popout"})
            return
        if kind in ("text", "save", "remove"):
            value = urllib.parse.unquote(value).strip()
        if kind == "save":
            return self._save(value)
        if kind == "remove":
            self.cfg["saved"] = [s for s in self.saved() if s["url"] != value]
            return self.ctx.save_cfg()
        if kind == "video" and re.fullmatch(r"[\w-]{11}", value):
            return self._open(link_url("video", value))
        link = parse_link(value)
        if link:
            if link[0] == "playlist":
                first = self._feed(f"playlist_id={link[1]}")
                if first:                               # starts playing, with the list beside it
                    return self._open(f"{SITE}/watch?v={first[0][0]}&list={link[1]}")
            return self._open(link_url(*link), show=link[0] != "video", remember=link[0] == "video")
        if kind == "text" and value:
            self._open(f"{SITE}/results?" + urllib.parse.urlencode({"search_query": value}),
                       show=True, remember=False)

    # ---- saving ----
    def _save(self, text):
        title = ""
        if not text:                                    # what's playing
            st = self.web.request({"cmd": "status"}, timeout=1.5) if self.web.running() else None
            text, title = (st or {}).get("url", ""), (st or {}).get("title", "")
        link = parse_link(text)
        if not link:
            return
        if link[0] == "page" and re.match(r"/(@|c/|user/)", link[1]):
            cid = self._channel_id(SITE + link[1])
            title = link[1].split("/")[-1].lstrip("@")
            link = ("channel", cid) if cid else link
        url = link_url(*link)
        if any(s["url"] == url for s in self.saved()):
            return
        self.cfg["saved"] = self.saved() + [{"url": url, "title": title or self._title(link, url)}]
        self.ctx.save_cfg()

    def _title(self, link, url):
        if link[0] == "channel":
            self._feed(f"channel_id={link[1]}")
            return self._feeds.get(f"channel_id={link[1]}", (0, [], ""))[2] or url
        data = self.ctx.http_get_json(f"{SITE}/oembed?format=json&url=" + urllib.parse.quote(url, safe=""))
        return (data or {}).get("title") or url

    def _channel_id(self, page):
        blob = self.ctx.http_get_binary(page) or b""
        m = re.search(rb'channel_id=(UC[\w-]{22})', blob) or re.search(rb'"externalId":"(UC[\w-]{22})"', blob)
        return m.group(1).decode() if m else ""

    def _feed(self, query):
        """[(video id, title, date)] from a public feed, kept for FEED_AGE seconds."""
        at, videos, name = self._feeds.get(query, (0, [], ""))
        if time.time() - at < FEED_AGE:
            return videos
        try:
            root = ET.fromstring(self.ctx.http_get_binary(FEED + query))
            name = root.findtext("a:title", "", NS)
            videos = [(e.findtext("yt:videoId", "", NS), e.findtext("a:title", "", NS),
                       e.findtext("a:published", "", NS)[:10]) for e in root.findall("a:entry", NS)]
        except Exception as e:
            self.ctx.log(f"YouTube: feed {query} failed: {e}")
        self._feeds[query] = (time.time(), videos, name)
        return videos


PLUGIN_CLASS = YouTubeService
