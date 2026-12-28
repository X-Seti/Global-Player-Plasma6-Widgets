#!/usr/bin/env python3
#X-Seti - Nov 2026 - GlobalPlayer - embedded web player for streaming services
"""
A small Qt WebEngine window that hosts a service's own web player (e.g. deezer.com),
so Global Player can sign in and play without an external browser or desktop client.

* Persistent profile per service: sign in once, stays signed in.
* Closing the window only hides it; playback continues in the background.
* Controlled by the daemon over a local socket, one JSON object per line:
      {"cmd": "status"}                 -> {"ok": true, "loggedIn": .., "state": .., "title": ..}
      {"cmd": "play"|"pause"|"toggle"|"next"|"previous"}
      {"cmd": "volume", "value": 0..100}
      {"cmd": "open", "url": "...", "autoplay": true}
      {"cmd": "show", "url": "..."(optional)} | {"cmd": "hide"} | {"cmd": "quit"}

Options (--options JSON, from config.json "services": {"deezer": {...}}):
    theme                         "sync" (follow Plasma light/dark, default) | "dark" | "light" | "site"
    customCss                     path to a CSS file injected into the page, live-reloaded on save
                                  (default ~/.config/globalplayer/<service>.css if it exists)
    disableAnimations             true -> CSS that turns off animations/transitions
    disableHardwareAcceleration   true -> Chromium --disable-gpu (GPU/driver problems);
                                  default true on ARM boards, false elsewhere
    devtools                      true -> F12 / Ctrl+Shift+I opens the web inspector

Usage: webplayer.py --service deezer --url https://www.deezer.com/ --socket PATH --profile DIR [--show]
"""
import os, sys, json, time, signal, sqlite3, argparse, platform

from PyQt6.QtCore import QUrl, QTimer, Qt, QFileSystemWatcher, QSize, QEvent
from PyQt6.QtGui import QIcon, QKeySequence, QShortcut, QCursor
from PyQt6.QtNetwork import QLocalServer, QLocalSocket
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
                             QToolButton, QLabel, QSizePolicy, QFrame)
from PyQt6.QtWebEngineCore import QWebEngineProfile, QWebEnginePage, QWebEngineSettings, QWebEngineScript
from PyQt6.QtWebEngineWidgets import QWebEngineView

# ---------------------------------------------------------------- page scripts
# Each returns a JSON string. Deezer's web player exposes a global `dzPlayer`
# object (used by many userscripts); navigator.mediaSession and DOM buttons are
# fallbacks so a page change on Deezer's side degrades gracefully.
STATUS_JS = r"""
(function () {
  var out = {ready: false, playing: false, title: "", artist: "", album: "", art: "", url: location.href, pageTitle: document.title};
  try {
    var dz = window.dzPlayer;
    if (dz) {
      out.ready = true;
      try { out.playing = !!(dz.isPlaying && dz.isPlaying()); } catch (e) {}
      try {
        // getCurrentSong takes a field name, e.g. getCurrentSong('SNG_TITLE')
        var f = function (k) { try { return dz.getCurrentSong(k) || ""; } catch (e) { return ""; } };
        out.songId = String(f("SNG_ID") || "");
        out.title = f("SNG_TITLE");
        out.artist = f("ART_NAME");
        out.album = f("ALB_TITLE");
        var pic = f("ALB_PICTURE");
        if (pic) out.art = "https://cdn-images.dzcdn.net/images/cover/" + pic + "/250x250-000000-80-0-0.jpg";
      } catch (e) {}
    }
    var ms = navigator.mediaSession;
    if (ms && ms.metadata) {
      out.title = out.title || ms.metadata.title || "";
      out.artist = out.artist || ms.metadata.artist || "";
      out.album = out.album || ms.metadata.album || "";
      if (!out.art && ms.metadata.artwork && ms.metadata.artwork.length)
        out.art = ms.metadata.artwork[ms.metadata.artwork.length - 1].src || "";
    }
    if (!out.playing) {
      var media = document.querySelectorAll("audio, video");
      for (var i = 0; i < media.length; i++) if (!media[i].paused) { out.playing = true; break; }
      if (!out.playing && ms && ms.playbackState === "playing") out.playing = true;
    }
  } catch (e) { out.error = String(e); }
  return JSON.stringify(out);
})();
"""

# cmd -> dzPlayer call, then DOM fallback selectors
CONTROL_JS = r"""
(function (cmd) {
  function click(sels) {
    for (var i = 0; i < sels.length; i++) {
      var b = document.querySelector(sels[i]);
      if (b) { b.click(); return true; }
    }
    return false;
  }
  var dz = window.dzPlayer, done = false;
  try {
    if (dz && dz.control) {
      var playing = dz.isPlaying && dz.isPlaying();
      if (cmd === "play") { dz.control.play(); done = true; }
      else if (cmd === "pause") { dz.control.pause(); done = true; }
      else if (cmd === "toggle") { playing ? dz.control.pause() : dz.control.play(); done = true; }
      else if (cmd === "next") { dz.control.nextSong(); done = true; }
      else if (cmd === "previous") { dz.control.prevSong(); done = true; }
    }
  } catch (e) {}
  if (!done) {
    var P = ['[data-testid="play_button_play"]', 'button[aria-label="Play"]'];
    var Z = ['[data-testid="play_button_pause"]', 'button[aria-label="Pause"]'];
    if (cmd === "play") done = click(P);
    else if (cmd === "pause") done = click(Z);
    else if (cmd === "toggle") done = click(Z) || click(P);
    else if (cmd === "next") done = click(['[data-testid="next_track_button"]', 'button[aria-label="Next"]']);
    else if (cmd === "previous") done = click(['[data-testid="previous_track_button"]', 'button[aria-label="Back"]', 'button[aria-label="Previous"]']);
  }
  return JSON.stringify({done: done});
})(%s);
"""

VOLUME_JS = r"""
(function (v) {
  var done = false;
  try { if (window.dzPlayer && dzPlayer.control && dzPlayer.control.setVolume) { dzPlayer.control.setVolume(v); done = true; } } catch (e) {}
  var media = document.querySelectorAll("audio, video");
  for (var i = 0; i < media.length; i++) { media[i].volume = v; done = true; }
  return JSON.stringify({done: done});
})(%s);
"""

# Start a playlist/album/track through Deezer's own player object (no page navigation).
# Same call shape the 2025/26 "TanzenMusikShuffler" userscript uses for tracks.
PLAY_CONTEXT_JS = r"""
(function (kind, id) {
  var p = window.dzPlayer;
  if (!p || typeof p.play !== "function") return JSON.stringify({done: false, why: "no dzPlayer"});
  var ctxType = kind === "track" ? "track" : kind + "_page";
  try {
    p.play({type: kind, id: String(id), data: [], autoplay: true, radio: false,
            context: {ID: String(id), TYPE: ctxType, CONTEXT_ID: String(id)}});
    return JSON.stringify({done: true, kind: kind});
  } catch (e) { return JSON.stringify({done: false, why: String(e)}); }
})(%s, %s);
"""

# After opening a playlist/album page: press the page's main Play button once it appears
AUTOPLAY_JS = r"""
(function () {
  var sels = ['[data-testid="play"]', 'main button[aria-label="Play"]', 'main [data-testid="play_button"]',
              'main button[aria-label^="Play"]'];
  for (var i = 0; i < sels.length; i++) {
    var b = document.querySelector(sels[i]);
    if (b) { b.click(); return JSON.stringify({done: true, sel: sels[i]}); }
  }
  return JSON.stringify({done: false});
})();
"""


# ---- YouTube: its page player element has a public-style API (getVideoData, playVideo, ...) ----
YT_STATUS_JS = r"""
(function () {
  var out = {ready: false, playing: false, title: "", artist: "", album: "", art: "", url: location.href,
             pageTitle: document.title};
  try {
    out.attention = /^consent\./.test(location.hostname);
    // the cookie question laid over the page: the person's to answer
    var bump = document.querySelector("ytd-consent-bump-v2-lightbox tp-yt-paper-dialog, ytd-consent-bump-v2-lightbox #dialog");
    if (bump && bump.getClientRects().length) out.attention = true;
    var p = document.getElementById("movie_player");
    if (p && p.getVideoData && location.pathname === "/watch") {
      var d = p.getVideoData() || {};
      out.ready = true;
      out.songId = d.video_id || "";
      out.title = d.title || "";
      out.artist = d.author || "";
      out.playing = p.getPlayerState && p.getPlayerState() === 1;
      if (d.video_id) out.art = "https://i.ytimg.com/vi/" + d.video_id + "/mqdefault.jpg";
      var err = document.querySelector("ytd-player-error-message-renderer, yt-playability-error-supported-renderers");
      if (err && err.offsetParent && !out.playing) out.attention = true;
    }
  } catch (e) { out.error = String(e); }
  return JSON.stringify(out);
})();
"""

YT_CONTROL_JS = r"""
(function (cmd) {
  var p = document.getElementById("movie_player"), done = false;
  try {
    if (p && p.playVideo) {
      if (cmd === "toggle") cmd = p.getPlayerState() === 1 ? "pause" : "play";
      if (cmd === "play") { p.playVideo(); done = true; }
      else if (cmd === "pause") { p.pauseVideo(); done = true; }
      else if (cmd === "next") { p.nextVideo(); done = true; }
      else if (cmd === "previous") { p.previousVideo(); done = true; }
    }
  } catch (e) {}
  return JSON.stringify({done: done});
})(%s);
"""

YT_VOLUME_JS = r"""
(function (v) {
  var p = document.getElementById("movie_player");
  try { p.unMute(); p.setVolume(Math.round(v * 100)); return JSON.stringify({done: true}); } catch (e) {}
  return JSON.stringify({done: false});
})(%s);
"""

# Nobody sees the picture while the window is hidden: ask for the smallest one
YT_QUALITY_JS = r"""
(function (hidden) {
  try { document.getElementById("movie_player").setPlaybackQualityRange(hidden ? "tiny" : "auto", hidden ? "tiny" : "auto"); } catch (e) {}
})(%s);
"""

# Pop-out: only the video, filling the window (switches itself off on pages without one)
YT_MINI_JS = r"""
(function (on) {
  var id = "globalplayer-mini", el = document.getElementById(id);
  if (!on) { if (el) el.remove(); }
  else if (!el) {
    var w = 'html:has(ytd-watch-flexy:not([hidden])) ';
    el = document.createElement("style"); el.id = id;
    el.textContent =
      w + 'body{overflow:hidden!important}' +
      w + 'ytd-masthead,' + w + '#masthead-container,' + w + 'ytd-watch-flexy #secondary,' + w + 'ytd-watch-flexy #below,' +
      w + 'tp-yt-app-drawer,' + w + 'ytd-mini-guide-renderer{display:none!important}' +
      w + '#movie_player{position:fixed!important;left:0!important;top:0!important;width:100vw!important;' +
          'height:100vh!important;z-index:2147483000!important;background:#000!important;border-radius:0!important}' +
      // the video's holder has no height of its own, so sizes are the window's, not percentages
      w + '#movie_player .html5-video-container{position:absolute!important;left:0!important;top:0!important;' +
          'width:100vw!important;height:100vh!important}' +
      w + '#movie_player video{left:0!important;top:0!important;width:100vw!important;height:100vh!important;object-fit:contain!important}';
    (document.head || document.documentElement).appendChild(el);
    window.scrollTo(0, 0);
  }
  window.dispatchEvent(new Event("resize"));
})(%s);
"""

# service -> status, control and volume scripts (anything else: Deezer's)
SCRIPTS = {"youtube": (YT_STATUS_JS, YT_CONTROL_JS, YT_VOLUME_JS)}

NO_ANIMATIONS_CSS = """
*, *::before, *::after {
  animation-duration: 0s !important; animation-delay: 0s !important;
  transition-duration: 0s !important; transition-delay: 0s !important;
  scroll-behavior: auto !important;
}
"""

# Creates/updates one <style> element; re-run on every page load and on CSS changes
STYLE_JS = r"""
(function (css) {
  var el = document.getElementById("globalplayer-css");
  if (!el) {
    el = document.createElement("style");
    el.id = "globalplayer-css";
    (document.head || document.documentElement).appendChild(el);
  }
  el.textContent = css;
})(%s);
"""


APP_ICON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons",
                        "org.mooheda.globalplayer.svg")
RESIZE_MARGIN = 5


class TitleBar(QWidget):
    """Global Player's own title bar: icon, navigation, title, quit and window buttons.
    Dragging / double-click maximise go through the window manager (works on Wayland)."""

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setFixedHeight(38)
        self.setAutoFillBackground(True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 2, 4, 2)
        lay.setSpacing(2)

        icon = QLabel(self)
        icon.setPixmap(QIcon(APP_ICON).pixmap(QSize(22, 22), self.devicePixelRatioF()))
        icon.setToolTip("Global Player")
        lay.addWidget(icon)
        lay.addSpacing(6)

        # Text symbols if the icon theme lacks an icon
        fallback = {"go-previous": "\u2190", "go-home": "\u2302", "view-refresh": "\u21bb",
                    "tools-report-bug": "\u2699", "application-exit": "\u23fb",
                    "window-minimize": "\u2013", "window-maximize": "\u25a1",
                    "window-restore": "\u2752", "window-close": "\u2715"}
        self._fallback = fallback

        def button(icon_name, tip, slot):
            b = QToolButton(self)
            ic = QIcon.fromTheme(icon_name)
            if ic.isNull():
                b.setText(fallback.get(icon_name, "?"))
                f = b.font()
                f.setPointSizeF(f.pointSizeF() * 1.25)
                b.setFont(f)
            else:
                b.setIcon(ic)
            b.setIconSize(QSize(18, 18))
            b.setMinimumSize(30, 30)
            b.setAutoRaise(True)
            b.setToolTip(tip)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.clicked.connect(slot)
            lay.addWidget(b)
            return b

        view = win.view
        self.back = button("go-previous", "Back", view.back)
        button("go-home", "Home", lambda: view.load(QUrl(win.args.url)))
        button("view-refresh", "Reload", view.reload)
        if win.args.options.get("devtools"):
            button("tools-report-bug", "Developer tools (F12)", win.open_devtools)

        self.mini_btn = None
        if win.args.service == "youtube":
            self.mini_btn = button("view-restore", "Video only", lambda: win.set_mini(not win.mini))

        self.title = QLabel(win.windowTitle(), self)
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        f = self.title.font()
        f.setBold(True)
        self.title.setFont(f)
        lay.addWidget(self.title, 1)

        button("application-exit", f"Quit {win.args.title} player (stops playback)", win.shutdown)
        sep = QFrame(self)
        sep.setFrameShape(QFrame.Shape.VLine)
        sep.setFrameShadow(QFrame.Shadow.Sunken)
        lay.addWidget(sep)
        button("window-minimize", "Minimise", win.showMinimized)
        self.max_btn = button("window-maximize", "Maximise", self.toggle_maximise)
        button("window-close", "Close (keeps playing in the background)", win.close)

        view.urlChanged.connect(lambda _: self.back.setEnabled(view.history().canGoBack()))
        win.windowTitleChanged.connect(self.title.setText)

    def update_mini(self, on):
        if self.mini_btn is not None:
            self.mini_btn.setToolTip("Full page" if on else "Video only")
            ic = QIcon.fromTheme("view-fullscreen" if on else "view-restore")
            if ic.isNull():
                self.mini_btn.setText("\u25a3")
            else:
                self.mini_btn.setIcon(ic)

    def toggle_maximise(self):
        if self.win.isMaximized():
            self.win.showNormal()
        else:
            self.win.showMaximized()

    def update_max_icon(self):
        maxed = self.win.isMaximized()
        name = "window-restore" if maxed else "window-maximize"
        ic = QIcon.fromTheme(name)
        if ic.isNull():
            self.max_btn.setText(self._fallback[name])
        else:
            self.max_btn.setIcon(ic)
        self.max_btn.setToolTip("Restore" if maxed else "Maximise")

    def mousePressEvent(self, ev):
        if ev.button() == Qt.MouseButton.LeftButton:
            handle = self.win.windowHandle()
            if handle is not None:
                handle.startSystemMove()
            ev.accept()

    def mouseDoubleClickEvent(self, ev):
        if ev.button() == Qt.MouseButton.LeftButton:
            self.toggle_maximise()
            ev.accept()


class ResizeFrame(QWidget):
    """Thin border around the frameless window that resizes it via the window manager."""

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setMouseTracking(True)

    def _edges(self, pos):
        if self.win.isMaximized() or self.win.isFullScreen():
            return Qt.Edge(0)
        m, r = RESIZE_MARGIN, self.rect()
        e = Qt.Edge(0)
        if pos.x() <= m:
            e |= Qt.Edge.LeftEdge
        elif pos.x() >= r.width() - m:
            e |= Qt.Edge.RightEdge
        if pos.y() <= m:
            e |= Qt.Edge.TopEdge
        elif pos.y() >= r.height() - m:
            e |= Qt.Edge.BottomEdge
        return e

    def mouseMoveEvent(self, ev):
        e = self._edges(ev.position().toPoint())
        L, R, T, B = Qt.Edge.LeftEdge, Qt.Edge.RightEdge, Qt.Edge.TopEdge, Qt.Edge.BottomEdge
        if e in (L | T, R | B):
            shape = Qt.CursorShape.SizeFDiagCursor
        elif e in (R | T, L | B):
            shape = Qt.CursorShape.SizeBDiagCursor
        elif e in (L, R):
            shape = Qt.CursorShape.SizeHorCursor
        elif e in (T, B):
            shape = Qt.CursorShape.SizeVerCursor
        else:
            shape = Qt.CursorShape.ArrowCursor
        self.setCursor(QCursor(shape))

    def mousePressEvent(self, ev):
        e = self._edges(ev.position().toPoint())
        if ev.button() == Qt.MouseButton.LeftButton and e != Qt.Edge(0):
            handle = self.win.windowHandle()
            if handle is not None:
                handle.startSystemResize(e)
            ev.accept()


class PlayerWindow(QMainWindow):
    def __init__(self, args):
        super().__init__()
        self.args = args
        self.status_js, self.control_js, self.volume_js = SCRIPTS.get(
            args.service, (STATUS_JS, CONTROL_JS, VOLUME_JS))
        self.logged_in = False
        self.cookies_settled = False   # saved cookies load asynchronously
        self.quitting = False
        self.mini = False              # video-only pop-out
        self._full_size = None
        self._pending = None           # control command waiting for the player to load
        self._pending_tries = 0
        self.setWindowTitle(f"Global Player — {args.title}")
        self.resize(1100, 760)
        self.setWindowIcon(QIcon(APP_ICON))
        # Our own title bar instead of the window manager's
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)

        os.makedirs(args.profile, exist_ok=True)
        self.profile = QWebEngineProfile(f"globalplayer-{args.service}", self)
        self.profile.setPersistentStoragePath(args.profile)
        self.profile.setCachePath(os.path.join(args.profile, "cache"))
        self.profile.setPersistentCookiesPolicy(
            QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies)
        # Present as a normal Chrome so the service doesn't reject an "unknown browser"
        # - except YouTube: it checks its players, and one that claims to be plain Chrome but isn't
        # gets the first 60 seconds of a video and then "Something went wrong"
        if args.service != "youtube":
            ua = self.profile.httpUserAgent()
            ua = " ".join(p for p in ua.split() if not p.startswith("QtWebEngine/"))
            self.profile.setHttpUserAgent(ua)

        store = self.profile.cookieStore()
        store.cookieAdded.connect(self._cookie_added)
        store.cookieRemoved.connect(self._cookie_removed)
        store.loadAllCookies()
        self.logged_in = self._cookie_in_db()
        QTimer.singleShot(3000, lambda: setattr(self, "cookies_settled", True))

        self.page = QWebEnginePage(self.profile, self)
        s = self.page.settings()
        s.setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False)
        s.setAttribute(QWebEngineSettings.WebAttribute.LocalStorageEnabled, True)
        s.setAttribute(QWebEngineSettings.WebAttribute.FullScreenSupportEnabled, True)
        self.page.fullScreenRequested.connect(self._full_screen)
        s.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanOpenWindows, True)

        self.view = QWebEngineView(self)
        self.view.setPage(self.page)

        # ---- custom CSS (live reload) ----
        opts = args.options
        self.css_path = os.path.expanduser(opts.get("customCss") or
                                           f"~/.config/globalplayer/{args.service}.css")
        self.css_watch = QFileSystemWatcher(self)
        for p in (self.css_path, os.path.dirname(self.css_path)):
            if os.path.exists(p):
                self.css_watch.addPath(p)
        self.css_watch.fileChanged.connect(lambda _: QTimer.singleShot(200, self.apply_css))
        self.css_watch.directoryChanged.connect(lambda _: QTimer.singleShot(200, self.apply_css))
        self._css_script = None
        self.apply_css()

        # ---- developer tools ----
        self.devtools = None
        if opts.get("devtools"):
            for seq in ("F12", "Ctrl+Shift+I"):
                QShortcut(QKeySequence(seq), self, activated=self.open_devtools)

        # Frame (resize border) > title bar + page
        self.frame = ResizeFrame(self)
        outer = QVBoxLayout(self.frame)
        outer.setContentsMargins(RESIZE_MARGIN, RESIZE_MARGIN, RESIZE_MARGIN, RESIZE_MARGIN)
        outer.setSpacing(0)
        self.titlebar = TitleBar(self)
        outer.addWidget(self.titlebar)
        outer.addWidget(self.view, 1)
        self.setCentralWidget(self.frame)

        if args.service == "youtube":
            # the player appears a moment after the page
            self.view.loadFinished.connect(lambda ok: QTimer.singleShot(3000, self._picture_quality))
            self.view.loadFinished.connect(lambda ok: self.mini and self._apply_mini())
        self.view.load(QUrl(args.url))

        # control socket
        try:
            os.unlink(args.socket)
        except FileNotFoundError:
            pass
        self.server = QLocalServer(self)
        self.server.newConnection.connect(self._new_connection)
        if not self.server.listen(args.socket):
            print(f"webplayer: cannot listen on {args.socket}: {self.server.errorString()}", file=sys.stderr)
            sys.exit(2)

    # ---- login detection (Deezer's session cookie is 'arl') ----
    def _cookie_in_db(self):
        """Saved login cookie present and unexpired? QtWebEngine doesn't emit cookieAdded
        for cookies restored from disk, so read Chromium's cookie database directly."""
        path = os.path.join(self.args.profile, "Cookies")
        if not os.path.exists(path):
            return False
        try:
            con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=1)
            # Chromium time: microseconds since 1601-01-01
            now = int((time.time() + 11644473600) * 1_000_000)
            row = con.execute(
                "SELECT 1 FROM cookies WHERE name = ? AND host_key LIKE ? "
                "AND (has_expires = 0 OR expires_utc > ?) LIMIT 1",
                (self.args.login_cookie, "%" + self.args.cookie_domain, now)).fetchone()
            con.close()
            return row is not None
        except Exception:
            return False

    def _cookie_added(self, c):
        if bytes(c.name().data()).decode(errors="ignore") == self.args.login_cookie \
                and self.args.cookie_domain in c.domain():
            self.logged_in = True

    def _cookie_removed(self, c):
        if bytes(c.name().data()).decode(errors="ignore") == self.args.login_cookie \
                and self.args.cookie_domain in c.domain():
            self.logged_in = False

    # ---- window behaviour ----
    def _picture_quality(self):
        if self.args.service == "youtube" and not self.quitting:
            self.page.runJavaScript(YT_QUALITY_JS % json.dumps(not self.isVisible()))

    # ---- video pop-out (YouTube) ----
    def _apply_mini(self):
        self.page.runJavaScript(YT_MINI_JS.replace("%s", json.dumps(self.mini)))

    def set_mini(self, on):
        if on == self.mini:
            return
        self.mini = on
        if self.isMaximized():
            self.showNormal()
        if on:
            self._full_size = self.size()
            self.resize(640 + 2 * RESIZE_MARGIN, 360 + self.titlebar.height() + 2 * RESIZE_MARGIN)
        elif self._full_size is not None:
            self.resize(self._full_size)
        self._apply_mini()
        self.titlebar.update_mini(on)

    def _full_screen(self, req):
        req.accept()
        on = req.toggleOn()
        self.titlebar.setVisible(not on)
        if on:
            self._was_max = self.isMaximized()
            self.showFullScreen()
        elif getattr(self, "_was_max", False):
            self.showMaximized()
        else:
            self.showNormal()

    def showEvent(self, ev):
        super().showEvent(ev)
        self._picture_quality()

    def hideEvent(self, ev):
        super().hideEvent(ev)
        self._picture_quality()

    def closeEvent(self, ev):
        if self.quitting:
            ev.accept()
            return
        ev.ignore()          # keep playing in the background
        self.hide()

    def changeEvent(self, ev):
        if ev.type() == QEvent.Type.WindowStateChange:
            self.titlebar.update_max_icon()
            m = 0 if self.isMaximized() or self.isFullScreen() else RESIZE_MARGIN
            self.frame.layout().setContentsMargins(m, m, m, m)
        super().changeEvent(ev)

    def show_front(self, url=None):
        if url:
            self.view.load(QUrl(url))
        self.show()
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.raise_()
        self.activateWindow()

    # ---- socket protocol ----
    def _new_connection(self):
        while self.server.hasPendingConnections():
            sock = self.server.nextPendingConnection()
            sock.readyRead.connect(lambda s=sock: self._read(s))
            sock.disconnected.connect(sock.deleteLater)

    def _reply(self, sock, obj):
        try:
            if sock.state() == QLocalSocket.LocalSocketState.ConnectedState:
                sock.write((json.dumps(obj) + "\n").encode())
                sock.flush()
                sock.disconnectFromServer()
        except RuntimeError:
            pass  # socket already gone

    def _js(self, sock, code, extra=None):
        def done(result):
            try:
                data = json.loads(result) if isinstance(result, str) else {}
            except Exception:
                data = {}
            data["ok"] = True
            if extra:
                data.update(extra)
            self._reply(sock, data)
        self.page.runJavaScript(code, done)

    def _read(self, sock):
        while sock.canReadLine():
            line = bytes(sock.readLine()).decode(errors="ignore").strip()
            if not line:
                continue
            try:
                req = json.loads(line)
            except Exception:
                self._reply(sock, {"ok": False, "error": "bad json"})
                continue
            self._handle(sock, req)

    def _handle(self, sock, req):
        cmd = req.get("cmd", "")
        base = {"visible": self.isVisible(), "mini": self.mini}
        # Only report signed-out once saved cookies have had time to load
        if self.logged_in or self.cookies_settled:
            base["loggedIn"] = self.logged_in
        if cmd == "status":
            self._js(sock, self.status_js, base)
        elif cmd in ("play", "pause", "toggle", "next", "previous"):
            def done(result, sock=sock, cmd=cmd):
                try:
                    data = json.loads(result) if isinstance(result, str) else {}
                except Exception:
                    data = {}
                # Page still loading: keep trying play/toggle for a while
                if not data.get("done") and cmd in ("play", "toggle"):
                    self._pending, self._pending_tries = cmd, 0
                    QTimer.singleShot(1000, self._retry_pending)
                else:
                    self._pending = None
                self._reply(sock, dict(base, ok=True, **data))
            self.page.runJavaScript(self.control_js % json.dumps(cmd), done)
        elif cmd == "volume":
            v = max(0, min(100, int(req.get("value", 80)))) / 100.0
            self._js(sock, self.volume_js % json.dumps(v), base)
        elif cmd == "open":
            self.view.load(QUrl(req.get("url", self.args.url)))
            if req.get("autoplay"):
                self._autoplay_tries = 0
                QTimer.singleShot(2500, self._autoplay)
            self._reply(sock, dict(base, ok=True))
        elif cmd == "playContext":
            kind = req.get("kind", "playlist")
            ident = str(req.get("id", ""))
            first = str(req.get("firstTrack") or "")
            self._play_context(sock, base, kind, ident, first)
        elif cmd == "show":
            self.set_mini(False)
            self.show_front(req.get("url"))
            self._reply(sock, dict(base, ok=True, visible=True))
        elif cmd == "popout":
            def ready(result):
                try:
                    asking = json.loads(result).get("attention")
                except Exception:
                    asking = False
                self.set_mini(not asking)      # a question from YouTube needs the full page
                self.show_front()
                self._reply(sock, dict(base, ok=True, visible=True, mini=self.mini))
            self.page.runJavaScript(self.status_js, ready)
        elif cmd == "hide":
            self.hide()
            self._reply(sock, dict(base, ok=True, visible=False))
        elif cmd == "quit":
            self._reply(sock, {"ok": True})
            QTimer.singleShot(100, self.shutdown)
        else:
            self._reply(sock, {"ok": False, "error": f"unknown cmd {cmd}"})

    # ---- CSS / devtools ----
    def css_text(self):
        css = ""
        if self.args.options.get("disableAnimations"):
            css += NO_ANIMATIONS_CSS
        try:
            with open(self.css_path, encoding="utf-8") as f:
                css += "\n" + f.read()
            if self.css_path not in self.css_watch.files():
                self.css_watch.addPath(self.css_path)   # re-watch after editors replace the file
        except OSError:
            pass
        return css

    def apply_css(self):
        code = STYLE_JS % json.dumps(self.css_text())
        scripts = self.page.scripts()
        if self._css_script is not None:
            scripts.remove(self._css_script)
        sc = QWebEngineScript()
        sc.setName("globalplayer-css")
        sc.setSourceCode(code)
        sc.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentReady)
        sc.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        sc.setRunsOnSubFrames(False)
        scripts.insert(sc)
        self._css_script = sc
        self.page.runJavaScript(code)        # apply to the page that's already open

    def open_devtools(self):
        if self.devtools is None:
            self.devtools = QWebEngineView()
            self.devtools.setWindowTitle(f"Global Player — {self.args.title} developer tools")
            self.devtools.resize(1000, 700)
            self.page.setDevToolsPage(self.devtools.page())
        self.devtools.show()
        self.devtools.raise_()

    def shutdown(self):
        """Close cleanly so Chromium writes the login cookies to disk."""
        if self.quitting:
            return
        self.quitting = True
        try:
            self.server.close()
            os.unlink(self.args.socket)
        except Exception:
            pass
        self.hide()
        if self.devtools is not None:
            self.page.setDevToolsPage(None)
            self.devtools.close()
            self.devtools.deleteLater()
        # Page must go before its profile; deleting the profile flushes cookies/storage
        self.view.setPage(None)
        self.page.deleteLater()
        self.profile.deleteLater()
        QTimer.singleShot(300, QApplication.instance().quit)

    def _play_context(self, sock, base, kind, ident, first_track, tries=0):
        """Ask Deezer's player to start a playlist/album; if no track starts within a few
        seconds, fall back to playing the first track (known-good call)."""
        def song_id(cb):
            self.page.runJavaScript(
                "(function(){try{return String(dzPlayer.getCurrentSong('SNG_ID')||'')+'|'+"
                "(dzPlayer.isPlaying()?'1':'0')}catch(e){return '|0'}})()", cb)

        def started(before):
            def check(result):
                now_id, _, playing = str(result or "|0").partition("|")
                if playing == "1" and now_id and now_id != before:
                    print(f"webplayer: {kind} {ident} started", flush=True)
                    return
                if first_track:
                    print(f"webplayer: {kind} {ident} did not start; playing first track {first_track}",
                          flush=True)
                    self.page.runJavaScript(PLAY_CONTEXT_JS % (json.dumps("track"), json.dumps(first_track)))
                else:
                    print(f"webplayer: {kind} {ident} did not start", flush=True)
            QTimer.singleShot(4000, lambda: song_id(check))

        def go(result):
            before = str(result or "|").partition("|")[0]
            def done(res):
                try:
                    data = json.loads(res) if isinstance(res, str) else {}
                except Exception:
                    data = {}
                # Window still loading deezer.com: try again for up to ~20 s
                if not data.get("done") and data.get("why") == "no dzPlayer" and tries < 20:
                    QTimer.singleShot(1000, lambda: self._play_context(
                        sock, base, kind, ident, first_track, tries + 1))
                    return
                self._reply(sock, dict(base, ok=True, **data))
                if data.get("done") or first_track:
                    started(before)
            self.page.runJavaScript(PLAY_CONTEXT_JS % (json.dumps(kind), json.dumps(ident)), done)
        song_id(go)

    def _retry_pending(self):
        if not self._pending:
            return
        cmd = self._pending
        def done(result):
            try:
                ok = json.loads(result).get("done")
            except Exception:
                ok = False
            self._pending_tries += 1
            if ok or self._pending_tries >= 20:
                self._pending = None
            else:
                QTimer.singleShot(1000, self._retry_pending)
        self.page.runJavaScript(self.control_js % json.dumps(cmd), done)

    def _autoplay(self):
        def done(result):
            try:
                ok = json.loads(result).get("done")
            except Exception:
                ok = False
            self._autoplay_tries += 1
            if not ok and self._autoplay_tries < 8:
                QTimer.singleShot(1500, self._autoplay)
        self.page.runJavaScript(AUTOPLAY_JS, done)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--service", required=True)
    ap.add_argument("--title", default="")
    ap.add_argument("--url", required=True)
    ap.add_argument("--socket", required=True)
    ap.add_argument("--profile", required=True)
    ap.add_argument("--icon", default="")
    ap.add_argument("--login-cookie", default="arl")
    ap.add_argument("--cookie-domain", default="deezer.com")
    ap.add_argument("--show", action="store_true")
    ap.add_argument("--options", default="{}")
    args = ap.parse_args()
    args.title = args.title or args.service.capitalize()
    try:
        args.options = json.loads(args.options) or {}
    except Exception:
        args.options = {}

    flags = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "").split()
    # ARM boards (Orange Pi 5, Mali graphics): WebEngine can't share the page's image with Qt and
    # the window stays blank, so draw in software there unless config.json says false
    if args.options.get("disableHardwareAcceleration", platform.machine() in ("aarch64", "armv7l")):
        flags += ["--disable-gpu", "--disable-gpu-compositing"]

    app = QApplication(sys.argv[:1])

    # Light/dark: tell pages which colour scheme to prefer (prefers-color-scheme)
    theme = (args.options.get("theme") or "sync").lower()
    if theme == "sync":
        dark = None
        try:
            cs = app.styleHints().colorScheme()          # Qt 6.5+
            if cs != Qt.ColorScheme.Unknown:
                dark = cs == Qt.ColorScheme.Dark
        except AttributeError:
            pass
        if dark is None:
            dark = app.palette().window().color().lightness() < 128
        theme = "dark" if dark else "light"
    if theme in ("dark", "light"):
        # Chromium PreferredColorScheme: 0 = dark, 1 = light
        flags.append("--blink-settings=preferredColorScheme=" + ("0" if theme == "dark" else "1"))
    # Must be set before the first WebEngine object is created
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = " ".join(flags)
    app.setApplicationName(f"globalplayer-{args.service}")
    app.setDesktopFileName("org.mooheda.globalplayer")
    app.setQuitOnLastWindowClosed(False)
    w = PlayerWindow(args)
    if args.show:
        w.show_front()
    # SIGTERM/SIGINT (logout, systemctl stop, pkill): shut down cleanly to keep the login
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *a: QTimer.singleShot(0, w.shutdown))
    tick = QTimer()            # lets Python run signal handlers while Qt's loop is busy
    tick.timeout.connect(lambda: None)
    tick.start(500)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
