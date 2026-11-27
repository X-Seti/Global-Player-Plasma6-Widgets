#X-Seti - Nov 2026 - GlobalPlayer - real audio level meter
"""
Real VU / spectrum levels for the Global Player widget.

Captures the default output's monitor (PipeWire / PulseAudio), so the meters
follow whatever is actually audible: radio (mpv), local media played by the
widget, and service plugins such as Spotify or Deezer.

Capture only runs while the widget asks for it (MeterKeepAlive over D-Bus)
and stops a few seconds after the last request, so nothing is recorded
while the popup is closed or nothing is playing.

Levels are written atomically to  $XDG_RUNTIME_DIR/gpd-levels.json  so the
widget can read them with a plain `cat` instead of a Python D-Bus call
every 50 ms.

Payload:
    {"t": <unix time>, "left": 0..1, "right": 0..1,
     "peakL": 0..1, "peakR": 0..1, "bands": [0..1 x BANDS], "backend": "parec"}
"""
import os, json, math, time, shutil, threading, subprocess
from array import array

try:
    import numpy as np
except Exception:  # numpy is optional: without it there are no real bands
    np = None

RATE = 22050
CHANNELS = 2
CHUNK_MS = 40
FFT_SIZE = 2048
BANDS = 32
BAND_LO_HZ = 40.0
BAND_HI_HZ = 10500.0
IDLE_TIMEOUT = 6.0          # seconds after last keepalive before capture stops
FLOOR_DB = -54.0            # bottom of the meter scale
TILT_DB_PER_OCT = 3.0       # spectrum tilt so music doesn't look bass-heavy

LEVELS_FILE = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp", "gpd-levels.json")


def db_to_unit(db, floor_db=FLOOR_DB):
    """Map dBFS (floor..0) onto 0..1."""
    if db <= floor_db:
        return 0.0
    if db >= 0.0:
        return 1.0
    return (db - floor_db) / (-floor_db)


def amp_to_db(a):
    return 20.0 * math.log10(a) if a > 1e-9 else -120.0


def stereo_levels(raw):
    """Peak + RMS per channel from interleaved s16le stereo bytes.
    Returns (rmsL, rmsR, peakL, peakR) as linear 0..1 amplitudes."""
    s = array("h")
    s.frombytes(raw[: len(raw) - (len(raw) % 4)])
    if not s:
        return 0.0, 0.0, 0.0, 0.0
    if np is not None:
        a = np.frombuffer(s.tobytes(), dtype=np.int16).astype(np.float32) / 32768.0
        l, r = a[0::2], a[1::2]
        return (float(np.sqrt(np.mean(l * l))), float(np.sqrt(np.mean(r * r))),
                float(np.max(np.abs(l))), float(np.max(np.abs(r))))
    l, r = s[0::2], s[1::2]
    n = len(l) or 1
    sl = sum(x * x for x in l)
    sr = sum(x * x for x in r)
    pl = max((abs(x) for x in l), default=0)
    pr = max((abs(x) for x in r), default=0)
    return (math.sqrt(sl / n) / 32768.0, math.sqrt(sr / n) / 32768.0,
            pl / 32768.0, pr / 32768.0)


class _Spectrum:
    """Log-spaced band levels from a rolling mono buffer (needs numpy)."""

    def __init__(self, rate=RATE, size=FFT_SIZE, bands=BANDS):
        self.rate, self.size, self.bands = rate, size, bands
        self.buf = np.zeros(size, dtype=np.float32)
        self.win = np.hanning(size).astype(np.float32)
        freqs = np.fft.rfftfreq(size, 1.0 / rate)
        hi = min(BAND_HI_HZ, rate / 2.0 - 1)
        edges = np.geomspace(BAND_LO_HZ, hi, bands + 1)
        self.ranges = []
        for i in range(bands):
            lo_bin = int(np.searchsorted(freqs, edges[i]))
            hi_bin = int(np.searchsorted(freqs, edges[i + 1]))
            hi_bin = max(hi_bin, lo_bin + 1)
            centre = math.sqrt(edges[i] * edges[i + 1])
            tilt = TILT_DB_PER_OCT * math.log2(centre / 1000.0)
            self.ranges.append((lo_bin, hi_bin, tilt))
        # amplitude of a full-scale sine through a Hann window == N/4
        self.norm = 4.0 / size

    def push(self, raw):
        a = np.frombuffer(raw[: len(raw) - (len(raw) % 4)], dtype=np.int16).astype(np.float32)
        if a.size == 0:
            return [0.0] * self.bands
        mono = (a[0::2] + a[1::2]) * (0.5 / 32768.0)
        n = mono.size
        if n >= self.size:
            self.buf[:] = mono[-self.size:]
        else:
            self.buf = np.roll(self.buf, -n)
            self.buf[-n:] = mono
        mag = np.abs(np.fft.rfft(self.buf * self.win)) * self.norm
        out = []
        for lo, hi, tilt in self.ranges:
            amp = float(np.max(mag[lo:hi])) if hi > lo else 0.0
            out.append(round(db_to_unit(amp_to_db(amp) + tilt), 3))
        return out


def _capture_commands():
    """Candidate commands that write raw s16le stereo of the default sink monitor to stdout."""
    cmds = []
    if shutil.which("parec"):
        cmds.append(("parec", ["parec", "--raw", "--format=s16le", f"--channels={CHANNELS}",
                               f"--rate={RATE}", "--latency-msec=20",
                               "--device=@DEFAULT_MONITOR@",
                               "--client-name=GlobalPlayer", "--stream-name=VU meter"]))
    if shutil.which("pw-record"):
        cmds.append(("pw-record", ["pw-record", "--rate", str(RATE), "--channels", str(CHANNELS),
                                   "--format", "s16", "--latency", "20ms",
                                   "-P", "{ stream.capture.sink = true node.name = GlobalPlayerVU "
                                         "media.name = \"VU meter\" }", "-"]))
    return cmds


class LevelMeter:
    def __init__(self, out_path=LEVELS_FILE, log=None):
        self.out_path = out_path
        self.log = log or (lambda msg: None)
        self._lock = threading.Lock()
        self._last_keepalive = 0.0
        self._thread = None
        self._proc = None
        self.backend = ""
        self.levels = self._zero()
        self._write(self.levels)

    # ---- public -----------------------------------------------------------
    def keepalive(self):
        self._last_keepalive = time.time()
        with self._lock:
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._run, name="gpd-levels", daemon=True)
                self._thread.start()

    def get(self):
        return dict(self.levels)

    def available(self):
        return bool(_capture_commands())

    def stop(self):
        self._last_keepalive = 0.0
        self._kill()

    # ---- internals --------------------------------------------------------
    @staticmethod
    def _zero():
        return {"t": time.time(), "left": 0.0, "right": 0.0, "peakL": 0.0, "peakR": 0.0,
                "bands": [], "backend": ""}

    def _write(self, payload):
        try:
            tmp = self.out_path + ".tmp"
            with open(tmp, "w") as f:
                json.dump(payload, f, separators=(",", ":"))
            os.replace(tmp, self.out_path)
        except Exception:
            pass

    def _kill(self):
        p, self._proc = self._proc, None
        if p:
            try:
                p.terminate()
                p.wait(timeout=1)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass

    def _spawn(self):
        for name, cmd in _capture_commands():
            try:
                p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     bufsize=0)
                time.sleep(0.15)
                if p.poll() is None:
                    self.backend = name
                    self.log(f"Level meter capture started via {name}")
                    return p
            except Exception as e:
                self.log(f"Level meter: {name} failed: {e}")
        self.log("Level meter: no capture backend (install pipewire-pulse/libpulse 'parec' or pipewire 'pw-record')")
        return None

    def _run(self):
        chunk = int(RATE * CHUNK_MS / 1000) * CHANNELS * 2
        spectrum = _Spectrum() if np is not None else None
        failures = 0
        while time.time() - self._last_keepalive < IDLE_TIMEOUT:
            if self._proc is None or self._proc.poll() is not None:
                self._proc = self._spawn()
                if self._proc is None:
                    failures += 1
                    time.sleep(min(5.0, 1.0 * failures))
                    continue
            try:
                raw = self._proc.stdout.read(chunk)
            except Exception:
                raw = b""
            if not raw:
                self._kill()
                time.sleep(0.2)
                continue
            rl, rr, pl, pr = stereo_levels(raw)
            # RMS of a full-scale sine is -3 dBFS: add 3 dB so a 0 dBFS sine reads full scale
            payload = {
                "t": round(time.time(), 3),
                "left": round(db_to_unit(amp_to_db(rl) + 3.0), 3),
                "right": round(db_to_unit(amp_to_db(rr) + 3.0), 3),
                "peakL": round(db_to_unit(amp_to_db(pl)), 3),
                "peakR": round(db_to_unit(amp_to_db(pr)), 3),
                "bands": spectrum.push(raw) if spectrum else [],
                "backend": self.backend,
            }
            self.levels = payload
            self._write(payload)
        self._kill()
        self.levels = self._zero()
        self._write(self.levels)
        self.log("Level meter capture stopped (idle)")
