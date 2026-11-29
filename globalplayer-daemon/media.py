#X-Seti - Nov 2026 - GlobalPlayer - local media library: queue, M3U playlists, cameras
"""
Backs the widget's Media / Stream mode.

* Queue  - the current playlist being played/edited. Kept here (not in the widget) so
           big folders are scanned in Python and survive plasmashell restarts
           (~/.cache/globalplayer/media-queue.json).
* Playlists - standard extended M3U (.m3u8, UTF-8) in ~/Music/Playlists by default
           (config "playlistDir"), so VLC / mpv / Elisa can open them too.
* Cameras - IP / CCTV cameras (rtsp/http URLs). Passwords are kept in the secret store
           (KWallet, else a 0600 file), never written into playlist files: a camera in a
           playlist is saved as its URL without credentials plus a "#EXTGPCAM:<id>" line,
           and credentials are added back when the playlist is loaded.
           Local webcams are detected by the widget (Qt MediaDevices) and saved in
           playlists as v4l2:///dev/videoN.

Everything goes through one D-Bus method, MediaRequest(base64(urlencoded JSON)) -> JSON,
so arbitrary file names never touch a shell command line.
"""
import os, json, time, uuid, shutil, subprocess, urllib.parse

AUDIO_EXT = {".mp3", ".flac", ".ogg", ".oga", ".opus", ".m4a", ".aac", ".wav", ".wma", ".alac", ".aiff", ".ape"}
VIDEO_EXT = {".mp4", ".mkv", ".webm", ".avi", ".mov", ".m4v", ".ts", ".m2ts", ".mpg", ".mpeg", ".wmv", ".flv", ".3gp", ".ogv"}
PLAYLIST_EXT = {".m3u", ".m3u8"}
MAX_SCAN = 5000
QUEUE_FILE = os.path.expanduser("~/.cache/globalplayer/media-queue.json")


def media_kind(path_or_url):
    low = path_or_url.lower()
    if low.startswith("v4l2://"):
        return "webcam"
    if low.startswith(("rtsp://", "rtsps://", "rtmp://")):
        return "camera"
    ext = os.path.splitext(urllib.parse.urlparse(low).path if "://" in low else low)[1]
    if ext in AUDIO_EXT:
        return "audio"
    if ext in VIDEO_EXT:
        return "video"
    return "stream" if "://" in low else "file"


def title_from(path_or_url):
    if "://" in path_or_url and not path_or_url.startswith("file://"):
        p = urllib.parse.urlparse(path_or_url)
        return (p.hostname or path_or_url) + (p.path if p.path not in ("", "/") else "")
    path = urllib.parse.unquote(path_or_url[7:]) if path_or_url.startswith("file://") else path_or_url
    return os.path.splitext(os.path.basename(path))[0] or path


def strip_credentials(url):
    p = urllib.parse.urlsplit(url)
    if not (p.username or p.password):
        return url
    host = p.hostname or ""
    if ":" in host:
        host = f"[{host}]"
    if p.port:
        host += f":{p.port}"
    return urllib.parse.urlunsplit((p.scheme, host, p.path, p.query, p.fragment))


def add_credentials(url, user, password):
    if not user:
        return url
    p = urllib.parse.urlsplit(strip_credentials(url))
    cred = urllib.parse.quote(user, safe="")
    if password:
        cred += ":" + urllib.parse.quote(password, safe="")
    return urllib.parse.urlunsplit((p.scheme, f"{cred}@{p.netloc}", p.path, p.query, p.fragment))


def safe_name(name):
    name = "".join(c for c in name.strip() if c not in '/\\\0:*?"<>|')
    name = " ".join(name.split()).strip(". ")
    return name[:120] or "Playlist"


class MediaLibrary:
    def __init__(self, cfg, save_cfg, secret_read, secret_store, log):
        self.cfg = cfg
        self.save_cfg = save_cfg
        self.secret_read = secret_read
        self.secret_store = secret_store
        self.log = log
        self.queue = {"name": "", "path": "", "items": [], "dirty": False}
        try:
            with open(QUEUE_FILE, encoding="utf-8") as f:
                q = json.load(f)
            if isinstance(q.get("items"), list):
                self.queue.update(q)
        except Exception:
            pass

    # ------------------------------------------------------------------ helpers
    @property
    def playlist_dir(self):
        d = self.cfg.get("playlistDir") or os.path.expanduser("~/Music/Playlists")
        return os.path.expanduser(d)

    def _persist_queue(self):
        try:
            os.makedirs(os.path.dirname(QUEUE_FILE), exist_ok=True)
            tmp = QUEUE_FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.queue, f)
            os.replace(tmp, QUEUE_FILE)
        except Exception as e:
            self.log(f"Media: saving queue failed: {e}")

    def _cameras(self):
        return self.cfg.setdefault("cameras", [])

    def _camera(self, cam_id):
        for c in self._cameras():
            if c.get("id") == cam_id:
                return c
        return None

    def _camera_play_url(self, cam):
        pw = self.secret_read(f"camera_{cam['id']}") if cam.get("user") else ""
        return add_credentials(cam.get("url", ""), cam.get("user", ""), pw)

    def _for_widget(self, item):
        """Item as sent to the widget: camera items get credentials added (playUrl)."""
        out = dict(item)
        if item.get("cam"):
            cam = self._camera(item["cam"])
            if cam:
                out["playUrl"] = self._camera_play_url(cam)
        return out

    def _queue_out(self):
        q = dict(self.queue)
        q["items"] = [self._for_widget(i) for i in self.queue["items"]]
        return q

    def _item(self, path_or_url, title=None):
        url = path_or_url
        if url.startswith("/"):
            url = "file://" + urllib.parse.quote(url)
        return {"title": title or title_from(path_or_url), "url": url, "kind": media_kind(path_or_url)}

    def _scan(self, path):
        """Media files under path (recursive, sorted naturally by folder then name)."""
        found = []
        for root, dirs, files in os.walk(path, followlinks=False):
            dirs[:] = sorted((d for d in dirs if not d.startswith(".")), key=str.lower)
            for name in sorted(files, key=str.lower):
                ext = os.path.splitext(name)[1].lower()
                if ext in AUDIO_EXT or ext in VIDEO_EXT:
                    found.append(os.path.join(root, name))
                    if len(found) >= MAX_SCAN:
                        return found
        return found

    # ------------------------------------------------------------------ M3U
    def list_playlists(self):
        d = self.playlist_dir
        out = []
        if os.path.isdir(d):
            for name in sorted(os.listdir(d), key=str.lower):
                p = os.path.join(d, name)
                if os.path.splitext(name)[1].lower() in PLAYLIST_EXT and os.path.isfile(p):
                    try:
                        with open(p, encoding="utf-8", errors="replace") as f:
                            count = sum(1 for ln in f if ln.strip() and not ln.startswith("#"))
                    except OSError:
                        count = 0
                    out.append({"name": os.path.splitext(name)[0], "path": p, "count": count})
        return out

    def read_m3u(self, path):
        items, title, cam = [], None, None
        base = os.path.dirname(path)
        with open(path, encoding="utf-8", errors="replace") as f:
            for raw in f:
                ln = raw.strip().lstrip("﻿")
                if not ln:
                    continue
                if ln.startswith("#EXTINF:"):
                    title = ln.split(",", 1)[1].strip() if "," in ln else None
                    continue
                if ln.startswith("#EXTGPCAM:"):
                    cam = ln[len("#EXTGPCAM:"):].strip()
                    continue
                if ln.startswith("#"):
                    continue
                entry = ln
                if "://" not in entry and not entry.startswith("/"):
                    entry = os.path.normpath(os.path.join(base, entry))   # relative path
                it = self._item(entry, title)
                if cam:
                    it["cam"] = cam
                    it["kind"] = "camera"
                items.append(it)
                title, cam = None, None
        return items

    def write_m3u(self, path, name, items):
        lines = ["#EXTM3U", f"#PLAYLIST:{name}"]
        for it in items:
            url = it["url"]
            if url.startswith("file://"):
                url = urllib.parse.unquote(url[7:])
            lines.append(f"#EXTINF:-1,{it.get('title') or title_from(url)}")
            if it.get("cam"):
                lines.append(f"#EXTGPCAM:{it['cam']}")
                url = strip_credentials(url)
            lines.append(url)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        os.replace(tmp, path)

    # ------------------------------------------------------------------ request entry point
    def handle(self, req):
        op = req.get("op", "")
        fn = getattr(self, "op_" + op, None)
        if fn is None:
            return {"op": op, "ok": False, "error": f"Unknown media request '{op}'"}
        try:
            out = fn(req) or {}
        except Exception as e:
            self.log(f"Media {op} failed: {e}")
            out = {"ok": False, "error": f"{op}: {e}"}
        out.setdefault("ok", "error" not in out)
        out["op"] = op
        if op not in ("state", "listPlaylists", "cameras"):
            self._persist_queue()
        return out

    # ---- state ----
    def op_state(self, req):
        return {"queue": self._queue_out(), "playlists": self.list_playlists(),
                "cameras": self._cameras_out(), "playlistDir": self.playlist_dir}

    def op_listPlaylists(self, req):
        return {"playlists": self.list_playlists(), "playlistDir": self.playlist_dir}

    # ---- queue editing ----
    def op_add(self, req):
        """paths: files, folders (scanned recursively) or URLs. play: start the first added."""
        start = len(self.queue["items"])
        added = 0
        for p in req.get("paths") or []:
            p = str(p)
            if p.startswith("file://"):
                p = urllib.parse.unquote(p[7:])
            if os.path.isdir(p):
                for f in self._scan(p):
                    self.queue["items"].append(self._item(f))
                    added += 1
            elif os.path.splitext(p)[1].lower() in PLAYLIST_EXT and os.path.isfile(p):
                for it in self.read_m3u(p):
                    self.queue["items"].append(it)
                    added += 1
            elif p.startswith("/"):
                if os.path.isfile(p):
                    self.queue["items"].append(self._item(p, req.get("title")))
                    added += 1
            elif "://" in p:
                self.queue["items"].append(self._item(p, req.get("title")))
                added += 1
        if added:
            self.queue["dirty"] = True
        out = {"queue": self._queue_out(), "added": added}
        if req.get("play") and added:
            out["playIndex"] = start
        if not added:
            out["error"] = "No playable media found there"
        return out

    def op_remove(self, req):
        i = int(req.get("index", -1))
        if 0 <= i < len(self.queue["items"]):
            del self.queue["items"][i]
            self.queue["dirty"] = True
        return {"queue": self._queue_out()}

    def op_move(self, req):
        a, b = int(req.get("from", -1)), int(req.get("to", -1))
        items = self.queue["items"]
        if 0 <= a < len(items) and 0 <= b < len(items) and a != b:
            items.insert(b, items.pop(a))
            self.queue["dirty"] = True
        return {"queue": self._queue_out()}

    def op_clear(self, req):
        self.queue = {"name": "", "path": "", "items": [], "dirty": False}
        return {"queue": self._queue_out()}

    # ---- playlists ----
    def op_load(self, req):
        path = os.path.expanduser(req.get("path", ""))
        items = self.read_m3u(path)
        self.queue = {"name": os.path.splitext(os.path.basename(path))[0], "path": path,
                      "items": items, "dirty": False}
        out = {"queue": self._queue_out()}
        if req.get("play") and items:
            out["playIndex"] = 0
        return out

    def op_save(self, req):
        name = safe_name(req.get("name") or self.queue.get("name") or "Playlist")
        if req.get("name") or not self.queue.get("path"):
            path = os.path.join(self.playlist_dir, name + ".m3u8")
            if os.path.exists(path) and path != self.queue.get("path") and not req.get("overwrite"):
                return {"error": f'A playlist called "{name}" already exists', "exists": path,
                        "queue": self._queue_out()}
        else:
            path = self.queue["path"]
            name = os.path.splitext(os.path.basename(path))[0]
        self.write_m3u(path, name, self.queue["items"])
        self.queue.update({"name": name, "path": path, "dirty": False})
        self.log(f"Media: saved playlist {path} ({len(self.queue['items'])} items)")
        return {"queue": self._queue_out(), "playlists": self.list_playlists()}

    def op_deletePlaylist(self, req):
        path = os.path.realpath(os.path.expanduser(req.get("path", "")))
        if os.path.dirname(path) != os.path.realpath(self.playlist_dir) or \
                os.path.splitext(path)[1].lower() not in PLAYLIST_EXT:
            return {"error": "Can only delete playlists in the playlist folder"}
        trashed = False
        for cmd in (["kioclient6", "move", path, "trash:/"], ["gio", "trash", path]):
            if shutil.which(cmd[0]):
                try:
                    trashed = subprocess.run(cmd, capture_output=True, timeout=10).returncode == 0
                except Exception:
                    trashed = False
                if trashed:
                    break
        if not trashed:
            os.remove(path)
        if self.queue.get("path") == path:
            self.queue.update({"path": "", "dirty": True})
        self.log(f"Media: deleted playlist {path} ({'trash' if trashed else 'removed'})")
        return {"queue": self._queue_out(), "playlists": self.list_playlists(), "trashed": trashed}

    # ---- cameras ----
    def _cameras_out(self):
        return [{"id": c["id"], "name": c.get("name", ""), "url": c.get("url", ""),
                 "user": c.get("user", ""), "hasPassword": bool(c.get("user") and
                                                               self.secret_read(f"camera_{c['id']}")),
                 "playUrl": self._camera_play_url(c)} for c in self._cameras()]

    def op_cameras(self, req):
        return {"cameras": self._cameras_out()}

    def op_saveCamera(self, req):
        url = (req.get("url") or "").strip()
        if "://" not in url:
            return {"error": "Camera URL must start with rtsp://, http:// or https://"}
        # credentials typed into the URL move to the user/password fields
        p = urllib.parse.urlsplit(url)
        user = (req.get("user") or urllib.parse.unquote(p.username or "")).strip()
        password = req.get("password")
        if password is None and p.password:
            password = urllib.parse.unquote(p.password)
        cam_id = req.get("id") or uuid.uuid4().hex[:10]
        cam = self._camera(cam_id)
        if cam is None:
            cam = {"id": cam_id}
            self._cameras().append(cam)
        cam.update({"name": (req.get("name") or p.hostname or "Camera").strip(),
                    "url": strip_credentials(url), "user": user})
        if password is not None and password != "":
            self.secret_store(f"camera_{cam_id}", password)
        self.save_cfg()
        return {"cameras": self._cameras_out(), "queue": self._queue_out()}

    def op_deleteCamera(self, req):
        cam_id = req.get("id")
        self.cfg["cameras"] = [c for c in self._cameras() if c.get("id") != cam_id]
        self.secret_store(f"camera_{cam_id}", "")
        self.save_cfg()
        return {"cameras": self._cameras_out()}

    def op_addCamera(self, req):
        """Add a saved IP camera to the queue (play: start it)."""
        cam = self._camera(req.get("id"))
        if not cam:
            return {"error": "Camera not found"}
        start = len(self.queue["items"])
        self.queue["items"].append({"title": cam.get("name", "Camera"), "url": cam["url"],
                                    "kind": "camera", "cam": cam["id"]})
        self.queue["dirty"] = True
        out = {"queue": self._queue_out()}
        if req.get("play"):
            out["playIndex"] = start
        return out
