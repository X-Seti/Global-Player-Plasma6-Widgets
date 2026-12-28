#X-Seti - Nov 2026 - GlobalPlayer - client for webplayer.py (embedded service player)
import os, sys, json, time, socket, subprocess

from .desktop import refresh_env

DAEMON_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEBPLAYER = os.path.join(DAEMON_DIR, "webplayer.py")
RUNTIME_DIR = os.environ.get("XDG_RUNTIME_DIR") or "/tmp"
PROFILE_ROOT = os.path.expanduser("~/.local/share/globalplayer/web")
LOG_DIR = os.path.expanduser("~/.cache/globalplayer")

_webengine_ok = None


def webengine_available():
    """PyQt6 + QtWebEngine importable (checked once, in a subprocess)."""
    global _webengine_ok
    if _webengine_ok is None:
        try:
            p = subprocess.run([sys.executable, "-c",
                                "import PyQt6.QtWebEngineWidgets, PyQt6.QtWebEngineCore"],
                               capture_output=True, timeout=15)
            _webengine_ok = p.returncode == 0
        except Exception:
            _webengine_ok = False
    return _webengine_ok


class WebPlayerClient:
    def __init__(self, service, title, url, icon="", login_cookie="", cookie_domain="", log=None,
                 options=None):
        self.service = service
        self.title = title
        self.url = url
        self.icon = icon
        self.login_cookie = login_cookie
        self.cookie_domain = cookie_domain
        self.log = log or (lambda m: None)
        self.options = options or (lambda: {})   # callable -> dict passed to webplayer --options
        self.socket_path = os.path.join(RUNTIME_DIR, f"gpd-web-{service}.sock")
        self.profile = os.path.join(PROFILE_ROOT, service)
        self.proc = None

    def request(self, obj, timeout=2.0):
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.settimeout(timeout)
            s.connect(self.socket_path)
            s.sendall((json.dumps(obj) + "\n").encode())
            buf = b""
            while not buf.endswith(b"\n"):
                chunk = s.recv(65536)
                if not chunk:
                    break
                buf += chunk
            s.close()
            return json.loads(buf.decode() or "{}")
        except Exception:
            return None

    def running(self):
        if not os.path.exists(self.socket_path):
            return False
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.settimeout(0.3)
            s.connect(self.socket_path)
            s.close()
            return True
        except Exception:
            return False

    def start(self, show=False, url=None, wait=6.0):
        """Start the player window if needed. Returns True once it answers."""
        if self.running():
            if show:
                self.request({"cmd": "show", "url": url} if url else {"cmd": "show"})
            return True
        if not webengine_available():
            self.log(f"{self.title}: PyQt6 WebEngine not installed (python-pyqt6-webengine)")
            return False
        if not refresh_env():
            self.log(f"{self.title}: no desktop session found, not opening the window")
            return False
        os.makedirs(LOG_DIR, exist_ok=True)
        cmd = [sys.executable, WEBPLAYER, "--service", self.service, "--title", self.title,
               "--url", url or self.url, "--socket", self.socket_path, "--profile", self.profile,
               "--icon", self.icon, "--login-cookie", self.login_cookie,
               "--cookie-domain", self.cookie_domain,
               "--options", json.dumps(self.options() or {})]
        if show:
            cmd.append("--show")
        logf = open(os.path.join(LOG_DIR, f"webplayer-{self.service}.log"), "ab")
        self.proc = subprocess.Popen(cmd, stdout=logf, stderr=logf, start_new_session=True)
        self.log(f"{self.title}: player window started (pid {self.proc.pid})")
        deadline = time.time() + wait
        while time.time() < deadline:
            if self.running():
                return True
            if self.proc.poll() is not None:
                self.log(f"{self.title}: player window exited ({self.proc.returncode}); "
                         f"see {LOG_DIR}/webplayer-{self.service}.log")
                return False
            time.sleep(0.1)
        return self.running()

    def stop(self):
        if self.running():
            self.request({"cmd": "quit"})
