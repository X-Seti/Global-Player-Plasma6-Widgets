#!/usr/bin/env python3
#X-Seti (Mooheda)- Aug12 2025 - GlobalPlayer - Plasma 6 Compatible
import os, json, time, re, hashlib, pathlib, threading, subprocess, tempfile
import dbus
import dbus.service
import dbus.mainloop.glib
from gi.repository import GLib

# Reported to the widget in GetState, so it can tell when it was updated but the
# running daemon is still the old one (support/set_version.sh keeps this in step)
VERSION = "3.9.2"

CONFIG_DIR = os.path.expanduser("~/.config/globalplayer")
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.json")
CACHE_DIR = os.path.expanduser("~/.cache/globalplayer")
ARTWORK_DIR = os.path.join(CACHE_DIR, "artwork")
LOG_DIR = os.path.expanduser("~/globalplayer")
LOG_FILE = os.path.join(LOG_DIR, "gp.logs")
STATIC_STATIONS_FILE = os.path.join(os.path.dirname(__file__), "stations_static.json")
# A station list of your own in ~/.config wins over the bundled one (the daemon may be
# running from inside the installed widget or a read-only system folder)
USER_STATIONS_FILE = os.path.join(CONFIG_DIR, "stations_static.json")

from playback_mpv import MPVPlayer
from levels import LevelMeter
from mpris_server import MprisServer
from media import MediaLibrary
from services import ServiceContext, load_plugins
from services.desktop import refresh_env

SECRETS_FILE = os.path.join(CONFIG_DIR, "secrets.json")

def ensure_dirs():
    os.makedirs(CONFIG_DIR, exist_ok=True)
    os.makedirs(LOG_DIR, exist_ok=True)
    os.makedirs(ARTWORK_DIR, exist_ok=True)

def load_cfg():
    ensure_dirs()
    if os.path.exists(CONFIG_FILE):
        try:
            return json.load(open(CONFIG_FILE))
        except Exception:
            pass
    return {"lastStation": "", "logging": False, "tokenStored": False, "volume": 80}

def save_cfg(cfg):
    ensure_dirs()
    with open(CONFIG_FILE, "w") as f:
        json.dump(cfg, f, indent=2)

def kwallet_store(key, value):
    for cmd in [
        ["kwalletcli6", "-f", "GlobalPlayer", "-e", key, "-v", value],
        ["kwalletcli5", "-f", "GlobalPlayer", "-e", key, "-v", value],
        ["kwalletcli", "-f", "GlobalPlayer", "-e", key, "-v", value],
    ]:
        try:
            p = subprocess.run(cmd, capture_output=True)
            if p.returncode == 0: return True
        except Exception:
            pass
    try:
        p = subprocess.run(["kwallet-query", "-w", "GlobalPlayer", "-f", "GlobalPlayer", key], input=value.encode(), capture_output=True)
        return p.returncode == 0
    except Exception:
        pass
    return False

def kwallet_read(key):
    for cmd in [["kwalletcli6","-f","GlobalPlayer","-r",key],
                ["kwalletcli5","-f","GlobalPlayer","-r",key],
                ["kwalletcli","-f","GlobalPlayer","-r",key]]:
        try:
            p = subprocess.run(cmd, capture_output=True, text=True)
            if p.returncode == 0:
                return p.stdout.strip()
        except Exception:
            continue
    return ""

def secret_store(key, value):
    """KWallet first; fall back to a 0600 file in the config dir."""
    if kwallet_store(key, value):
        return True
    ensure_dirs()
    data = {}
    try:
        data = json.load(open(SECRETS_FILE))
    except Exception:
        pass
    data[key] = value
    fd = os.open(SECRETS_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(data, f)
    return True

def secret_read(key):
    v = kwallet_read(key)
    if v:
        return v
    try:
        return json.load(open(SECRETS_FILE)).get(key, "")
    except Exception:
        return ""

DESKTOP_ID = "org.mooheda.globalplayer"
DESKTOP_ENTRY = f"""[Desktop Entry]
Type=Application
Name=Global Player
Comment=Radio, Deezer, Spotify and local media for KDE Plasma
Icon={DESKTOP_ID}
Exec=true
NoDisplay=true
Categories=AudioVideo;Audio;Player;
"""


def install_desktop_integration():
    """Icon + hidden .desktop entry so KWin (Wayland), notifications and Plasma's media
    controls show Global Player's icon for its windows. Only writes when changed."""
    changed = False
    src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons", DESKTOP_ID + ".svg")
    targets = [
        (os.path.expanduser(f"~/.local/share/icons/hicolor/scalable/apps/{DESKTOP_ID}.svg"), None),
        (os.path.expanduser(f"~/.local/share/applications/{DESKTOP_ID}.desktop"), DESKTOP_ENTRY),
    ]
    for dst, text in targets:
        try:
            data = text.encode() if text is not None else open(src, "rb").read()
            try:
                if open(dst, "rb").read() == data:
                    continue
            except OSError:
                pass
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst + ".tmp", "wb") as f:
                f.write(data)
            os.replace(dst + ".tmp", dst)
            changed = True
        except Exception:
            pass
    if changed:
        for tool in ("kbuildsycoca6", "kbuildsycoca5"):
            try:
                subprocess.Popen([tool], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 start_new_session=True)
                break
            except FileNotFoundError:
                continue


def http_get(url, headers=None, timeout=10):
    try:
        import requests
        r = requests.get(url, headers=headers or {}, timeout=timeout)
        if r.status_code == 200:
            return r.text
    except Exception:
        pass
    return ""

def http_get_json(url, headers=None, timeout=10):
    try:
        import requests
        r = requests.get(url, headers=headers or {}, timeout=timeout)
        if r.status_code == 200:
            return r.json()
    except Exception:
        pass
    return None

def http_get_binary(url, headers=None, timeout=10):
    try:
        import requests
        r = requests.get(url, headers=headers or {}, timeout=timeout)
        if r.status_code == 200:
            return r.content
    except Exception:
        pass
    return None

def discover_stations():
    # Merge static list with scraped list (best-effort)
    stations = {}
    # static first
    try:
        src = USER_STATIONS_FILE if os.path.exists(USER_STATIONS_FILE) else STATIC_STATIONS_FILE
        with open(src, "r") as f:
            for s in json.load(f):
                stations[s["name"]] = s["url"]
    except Exception:
        pass

    html = http_get("https://www.globalplayer.com/live/")
    if html:
        slugs = set(re.findall(r"/live/([a-z0-9\-]+)/", html))
        for slug in sorted(slugs):
            parts = slug.split("-")
            host_key = "".join([p.capitalize() for p in parts])
            candidate = f"https://media-ssl.musicradio.com/{host_key}"
            stations.setdefault(" ".join([p.capitalize() for p in parts]), candidate)

    return dict(sorted(stations.items(), key=lambda kv: kv[0].lower()))

def artwork_for(artist, title):
    if not (artist or title):
        return ""
    key = f"{artist}|{title}".lower().strip()
    h = hashlib.sha1(key.encode()).hexdigest()
    path = os.path.join(ARTWORK_DIR, h + ".jpg")
    if os.path.exists(path):
        return path
    # iTunes Search as best-effort
    q = (artist + " " + title).strip()
    if not q:
        return ""
    import urllib.parse
    url = "https://itunes.apple.com/search?entity=song&limit=1&term=" + urllib.parse.quote(q)
    data = http_get_json(url)
    if data and data.get("results"):
        art = data["results"][0].get("artworkUrl100") or data["results"][0].get("artworkUrl60")
        if art:
            art = art.replace("100x100bb.jpg", "300x300bb.jpg").replace("60x60bb.jpg", "300x300bb.jpg")
            blob = http_get_binary(art)
            if blob:
                with open(path, "wb") as f:
                    f.write(blob)
                return path
    return ""

class GlobalPlayerDaemon(dbus.service.Object):
    def __init__(self, bus):
        super().__init__(bus, '/org/mooheda/gpd')
        ensure_dirs()
        self.cfg = load_cfg()
        self.player = MPVPlayer()
        self.station = self.cfg.get("lastStation") or ""
        self.logging = bool(self.cfg.get("logging", False))
        self.volume = int(self.cfg.get("volume", 80))  # Default volume 80%
        self.stations = discover_stations()
        self.cookies = kwallet_read("cookies") or ""
        self._md_lock = threading.Lock()
        self._last_track_id = ""
        # Real audio levels for the widget's VU meters
        self.meter = LevelMeter(log=self._log_event)
        # Service plugins (Spotify, Deezer, user plugins)
        self.service_ctx = ServiceContext(
            bus=bus, cfg=self.cfg, save_cfg=lambda: save_cfg(self.cfg),
            secret_read=secret_read, secret_store=secret_store,
            http_get_json=http_get_json, http_get_binary=http_get_binary,
            artwork_dir=ARTWORK_DIR, log=self._log_event)
        self.services = load_plugins(self.service_ctx)
        self.active_service = self.cfg.get("activeService", "radio")
        if self.active_service not in self.services:
            self.active_service = "radio"
        # Desktop notification on track change (the widget's "Notifications" tick-box)
        self.track_notifications = bool(self.cfg.get("trackNotifications", False))
        # MPRIS player: media keys, Plasma media controls, lock screen
        self.mpris = MprisServer(bus, self)
        # Media / Stream mode: queue, M3U playlists, cameras
        self.media = MediaLibrary(self.cfg, lambda: save_cfg(self.cfg), secret_read, secret_store,
                                  self._log_event)

    @dbus.service.method("org.mooheda.gpd1", in_signature="s")
    def Play(self, stationName):
        url = self.stations.get(stationName)
        if not url:
            return
        self.station = stationName
        if self.active_service != "radio":
            self._switch_service("radio")
        self.player.play(url)
        self._log_event(f"Play station={stationName}")
        self.cfg["lastStation"] = stationName
        save_cfg(self.cfg)

    @dbus.service.method("org.mooheda.gpd1")
    def Pause(self):
        self.player.pause()
        self._log_event("Pause")

    @dbus.service.method("org.mooheda.gpd1")
    def Resume(self):
        self.player.resume()
        self._log_event("Resume")

    @dbus.service.method("org.mooheda.gpd1", in_signature="b")
    def SetLogging(self, enabled):
        self.logging = bool(enabled)
        self.cfg["logging"] = self.logging
        save_cfg(self.cfg)
        self._log_event(f"Logging enabled={self.logging}")

    @dbus.service.method("org.mooheda.gpd1", in_signature="i")
    def SetVolume(self, volume):
        # Ensure volume is within valid range
        volume = max(0, min(100, int(volume)))
        self.volume = volume
        self.cfg["volume"] = self.volume
        save_cfg(self.cfg)
        svc = self.services.get(self.active_service)
        if svc is not None:
            try:
                svc.set_volume(volume)
            except Exception:
                pass
            self._log_event(f"Volume ({svc.id}) set to {volume}%")
            return
        # Set volume in MPV player if it's playing
        try:
            self.player.set_volume(volume)
        except Exception:
            pass  # MPV might not be ready yet
        self._log_event(f"Volume set to {volume}%")

    @dbus.service.method("org.mooheda.gpd1", out_signature="i")
    def GetVolume(self):
        return self.volume

    @dbus.service.method("org.mooheda.gpd1", in_signature="s")
    def SetNotifications(self, enabled):
        """Desktop notification when the track changes (radio and Deezer)."""
        enabled_bool = str(enabled).lower() in ['true', '1', 'yes', 'on']
        self.track_notifications = enabled_bool
        self.cfg["trackNotifications"] = enabled_bool
        save_cfg(self.cfg)
        self._log_event(f"Track notifications {'enabled' if enabled_bool else 'disabled'}")

    @dbus.service.method("org.mooheda.gpd1", out_signature="s")
    def GetNowPlaying(self):
        svc = self.services.get(self.active_service)
        if svc is not None:
            return self._service_now_playing(svc)
        artist, title = self._radio_track()
        show = ""

        # Only log on change
        track_id = f"{artist} — {title}".strip()
        if self.logging and track_id and track_id != self._last_track_id:
            self._last_track_id = track_id
            self._log_event(f"NowPlaying station={self.station} artist={artist} title={title}")

        art_path = artwork_for(artist, title) if (artist or title) else ""

        payload = {
            "station": self.station,
            "artist": artist,
            "title": title,
            "show": show,
            "state": self.player.state,
            "artworkPath": art_path,
            "service": "radio"
        }
        return json.dumps(payload)

    def _radio_track(self):
        """(artist, title) from mpv stream metadata."""
        md = self.player.get_metadata() or {}
        artist = ""
        title = ""
        if "artist" in md and "title" in md:
            artist = md.get("artist") or ""
            title = md.get("title") or ""
        else:
            for key in ("icy-title", "StreamTitle"):
                if key in md:
                    parts = (md.get(key) or "").split(" - ", 1)
                    if len(parts) == 2:
                        artist, title = parts
                    else:
                        title = md.get(key) or ""
                    break
        return artist, title

    # ---- MPRIS support (called from mpris_server.py) ----------------------
    def source_snapshot(self):
        """Current source state for MPRIS. Runs in a background thread."""
        svc = self.services.get(self.active_service)
        if svc is not None:
            if not svc.wants_global_mpris():
                return {"publish": False, "state": "Stopped", "artist": "", "title": "",
                        "album": "", "art": "", "source": svc.id, "raise": False}
            st = svc.status()
            return {"publish": True, "state": st.get("state", "Stopped"),
                    "artist": st.get("artist", ""), "title": st.get("title", ""),
                    "album": st.get("album", ""), "art": st.get("artworkPath", ""),
                    "station": svc.name, "source": svc.id, "raise": True}
        artist, title = self._radio_track() if self.player.state != "Stopped" else ("", "")
        art = artwork_for(artist, title) if (artist or title) else ""
        return {"publish": True, "state": self.player.state, "artist": artist,
                "title": title or "", "album": self.station, "art": art,
                "station": self.station, "source": "radio", "raise": False}

    def _step_station(self, delta):
        names = sorted(self.stations.keys(), key=lambda n: n.lower())
        if not names:
            return
        try:
            i = names.index(self.station)
        except ValueError:
            i = -1 if delta > 0 else 0
        self.Play(names[(i + delta) % len(names)])

    def mpris_command(self, cmd):
        svc = self.services.get(self.active_service)
        if svc is not None:
            try:
                svc.command(cmd)
            except Exception as e:
                self._log_event(f"MPRIS {cmd} on {svc.id} failed: {e}")
            return
        state = self.player.state
        if cmd == "toggle":
            cmd = "pause" if state == "Playing" else "play"
        if cmd == "pause":
            if state == "Playing":
                self.Pause()
        elif cmd == "play":
            if state == "Paused":
                self.Resume()
            elif state != "Playing":
                names = sorted(self.stations.keys(), key=lambda n: n.lower())
                station = self.station if self.station in self.stations else (names[0] if names else "")
                if station:
                    self.Play(station)
        elif cmd == "next":
            self._step_station(1)
        elif cmd == "previous":
            self._step_station(-1)

    def mpris_raise(self):
        svc = self.services.get(self.active_service)
        if svc is not None:
            try:
                svc.raise_window()
            except Exception as e:
                self._log_event(f"MPRIS raise on {svc.id} failed: {e}")

    @dbus.service.method("org.mooheda.gpd1", out_signature="s")
    def GetState(self):
        payload = {
            "state": self.player.state,
            "station": self.station,
            "logging": self.logging,
            "volume": self.volume,
            "notifications": self.track_notifications,
            "service": self.active_service,
            "version": VERSION
        }
        return json.dumps(payload)

    @dbus.service.method("org.mooheda.gpd1", out_signature="s")
    def GetStations(self):
        names = list(self.stations.keys())
        names.sort(key=lambda s: s.lower())
        return json.dumps(names)

    @dbus.service.method("org.mooheda.gpd1")
    def SignIn(self):
        # Launch a Qt6 WebEngine view to login and capture cookies for *.globalplayer.com
        code = r'''import os, sys
try:
    from PyQt6 import QtWidgets, QtCore, QtWebEngineWidgets
    qt_version = 6
except ImportError:
    try:
        from PyQt5 import QtWidgets, QtCore, QtWebEngineWidgets
        qt_version = 5
    except ImportError:
        print("ERROR: Neither PyQt6 nor PyQt5 with WebEngine found", file=sys.stderr)
        sys.exit(1)

DOMAIN = ".globalplayer.com"

class LoginWindow(QtWebEngineWidgets.QWebEngineView):
    def __init__(self):
        super().__init__()
        if qt_version == 6:
            self.profile = QtWebEngineWidgets.QWebEngineProfile.defaultProfile()
            self.page().profile().cookieStore().cookieAdded.connect(self.onCookieAdded)
        else:
            self.profile = QtWebEngineWidgets.QWebEngineProfile.defaultProfile()
            self.page().profile().cookieStore().cookieAdded.connect(self.onCookieAdded)
        self.cookies = []
        self.setWindowTitle("Global Player — Sign In")
        self.resize(900, 740)
        self.load(QtCore.QUrl("https://www.globalplayer.com/login/"))

    def onCookieAdded(self, cookie):
        try:
            if qt_version == 6:
                name = cookie.name().data().decode()
                value = cookie.value().data().decode()
            else:
                name = bytes(cookie.name()).decode()
                value = bytes(cookie.value()).decode()
            domain = cookie.domain()
            if domain and (DOMAIN in domain):
                self.cookies.append(f"{name}={value}")
        except Exception:
            pass

    def closeEvent(self, ev):
        jar = "; ".join(sorted(set(self.cookies)))
        sys.stdout.write(jar)
        sys.stdout.flush()
        super().closeEvent(ev)

app = QtWidgets.QApplication(sys.argv)
w = LoginWindow()
w.show()
app.exec() if qt_version == 6 else app.exec_()
'''
        refresh_env()
        try:
            p = subprocess.run(["python3", "-c", code], capture_output=True, text=True)
            if p.returncode == 0 and p.stdout.strip():
                jar = p.stdout.strip()
                kwallet_store("cookies", jar)
                self._log_event("SignIn success (cookies stored)")
            else:
                self._log_event(f"SignIn failed: {p.stderr}")
        except Exception as e:
            self._log_event(f"SignIn failed or canceled: {e}")

    # ---- Media / Stream mode -----------------------------------------------
    @dbus.service.method("org.mooheda.gpd1", in_signature="s", out_signature="s")
    def MediaRequest(self, payload):
        """payload = base64(encodeURIComponent(JSON)) from the widget, so file names with
        quotes, $ or non-ASCII never pass through a shell command line unescaped."""
        import base64, urllib.parse
        try:
            req = json.loads(urllib.parse.unquote(base64.b64decode(str(payload)).decode("ascii")))
        except Exception as e:
            return json.dumps({"ok": False, "error": f"bad media request: {e}"})
        return json.dumps(self.media.handle(req))

    # ---- audio levels -----------------------------------------------------
    @dbus.service.method("org.mooheda.gpd1")
    def MeterKeepAlive(self):
        """Widget calls this every ~2 s while the visualiser is showing; capture
        stops automatically a few seconds after the last call."""
        self.meter.keepalive()

    @dbus.service.method("org.mooheda.gpd1", out_signature="s")
    def GetLevels(self):
        self.meter.keepalive()
        return json.dumps(self.meter.get())

    # ---- service plugins --------------------------------------------------
    def _switch_service(self, service_id):
        if service_id == self.active_service:
            return
        old = self.services.get(self.active_service)
        if old is not None:
            try:
                old.deactivate()
            except Exception as e:
                self._log_event(f"Service {old.id} deactivate failed: {e}")
        elif self.player.state == "Playing":
            self.player.pause()
        self.active_service = service_id
        self.cfg["activeService"] = service_id
        save_cfg(self.cfg)
        new = self.services.get(service_id)
        if new is not None:
            try:
                new.activate()
            except Exception as e:
                self._log_event(f"Service {service_id} activate failed: {e}")
        self._log_event(f"Active service = {service_id}")

    def _service_now_playing(self, svc):
        try:
            st = svc.status()
        except Exception as e:
            self._log_event(f"Service {svc.id} status failed: {e}")
            st = {}
        artist, title = st.get("artist", ""), st.get("title", "")
        track_id = f"{artist} — {title}".strip()
        if self.logging and title and track_id != self._last_track_id:
            self._last_track_id = track_id
            self._log_event(f"NowPlaying service={svc.id} artist={artist} title={title}")
        return json.dumps({
            "station": svc.name,
            "artist": artist,
            "title": title,
            "show": st.get("album", ""),
            "state": st.get("state", "Stopped"),
            "artworkPath": st.get("artworkPath", ""),
            "service": svc.id,
            "running": bool(st.get("running", False)),
        })

    @dbus.service.method("org.mooheda.gpd1", out_signature="s")
    def GetServices(self):
        out = [{"id": "radio", "name": "Global Radio", "icon": "radio", "available": True,
                "running": True, "canSignIn": True, "signedIn": self.cookies != "", "hint": ""}]
        for svc in self.services.values():
            try:
                out.append(svc.info())
            except Exception as e:
                self._log_event(f"Service {svc.id} info failed: {e}")
        return json.dumps({"active": self.active_service, "services": out})

    @dbus.service.method("org.mooheda.gpd1", in_signature="s")
    def SetActiveService(self, service_id):
        service_id = str(service_id)
        if service_id != "radio" and service_id not in self.services:
            return
        self._switch_service(service_id)

    @dbus.service.method("org.mooheda.gpd1", in_signature="s")
    def ServiceCommand(self, cmd):
        """play | pause | toggle | stop | next | previous on the active service."""
        cmd = str(cmd)
        svc = self.services.get(self.active_service)
        if svc is None:
            if cmd in ("pause", "stop"):
                self.Pause()
            elif cmd in ("play", "toggle") and self.player.state == "Paused":
                self.Resume()
            return
        try:
            svc.command(cmd)
        except Exception as e:
            self._log_event(f"Service {svc.id} command {cmd} failed: {e}")

    @dbus.service.method("org.mooheda.gpd1", out_signature="s")
    def GetServiceItems(self):
        svc = self.services.get(self.active_service)
        if svc is None:
            return json.dumps({"service": "radio", "items": [], "hint": ""})
        try:
            items = svc.list_items()
        except Exception as e:
            self._log_event(f"Service {svc.id} list_items failed: {e}")
            items = []
        return json.dumps({"service": svc.id, "items": items, "hint": svc.hint()})

    @dbus.service.method("org.mooheda.gpd1", in_signature="s")
    def PlayServiceItem(self, item_id):
        svc = self.services.get(self.active_service)
        if svc is None:
            return
        try:
            svc.play_item(str(item_id))
            self._log_event(f"Service {svc.id} play item {item_id}")
        except Exception as e:
            self._log_event(f"Service {svc.id} play_item failed: {e}")

    @dbus.service.method("org.mooheda.gpd1", out_signature="s")
    def ServiceSignIn(self):
        svc = self.services.get(self.active_service)
        if svc is None:
            return "Use the radio Sign In"
        try:
            msg = svc.sign_in()
        except Exception as e:
            msg = f"Sign-in failed: {e}"
        self._log_event(f"Service {svc.id} sign-in: {msg}")
        return msg

    def _log_event(self, text):
        ensure_dirs()
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"{timestamp} | {text}\n")

def main():
    install_desktop_integration()
    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    bus = dbus.SessionBus()
    name = dbus.service.BusName("org.mooheda.gpd", bus)
    gpd = GlobalPlayerDaemon(bus)
    loop = GLib.MainLoop()
    try:
        loop.run()
    except KeyboardInterrupt:
        pass

if __name__ == "__main__":
    main()
