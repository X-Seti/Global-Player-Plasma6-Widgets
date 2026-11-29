#X-Seti - Nov 2026 - GlobalPlayer - MPRIS player for the daemon
"""
Publishes Global Player as an MPRIS media player (org.mpris.MediaPlayer2.globalplayer)
so keyboard media keys, Plasma's media controls and the lock screen work with it.

It represents whichever source is active in Global Player: the Global radio stations,
or a service plugin that asks for it (wants_global_mpris(), e.g. Deezer playing inside
Global Player). When a service whose own app already exposes MPRIS is active (Spotify),
the name is released so Plasma doesn't show two players.

Also sends a desktop notification on track change when enabled.

State is sampled by a background thread once a second (mpv / web player sockets,
artwork downloads) and applied on the GLib main loop.
"""
import os, time, threading, hashlib

import dbus
import dbus.service
from gi.repository import GLib

BUS_NAME = "org.mpris.MediaPlayer2.globalplayer"
PATH = "/org/mpris/MediaPlayer2"
ROOT = "org.mpris.MediaPlayer2"
PLAYER = "org.mpris.MediaPlayer2.Player"
PROPS = "org.freedesktop.DBus.Properties"


def _s(x):
    return dbus.String(x or "")


class MprisServer(dbus.service.Object):
    def __init__(self, bus, daemon):
        super().__init__(bus, PATH)
        self.bus = bus
        self.d = daemon                 # GlobalPlayerDaemon
        self.published = False
        self.snap = {"state": "Stopped", "artist": "", "title": "", "album": "", "art": "",
                     "source": "radio", "raise": False}
        self._track_key = ""
        self._notify_id = 0
        self._stop = False
        threading.Thread(target=self._sampler, name="gpd-mpris", daemon=True).start()

    # ------------------------------------------------------------------ sampling
    def _sampler(self):
        while not self._stop:
            try:
                snap = self.d.source_snapshot()
            except Exception as e:
                snap = None
                self.d._log_event(f"MPRIS sample failed: {e}")
            if snap is not None:
                GLib.idle_add(self._apply, snap)
            time.sleep(1.0)

    def _apply(self, snap):
        want = bool(snap.pop("publish", False))
        if want != self.published:
            self._set_published(want)
        old = self.snap
        self.snap = snap
        key = f"{snap['source']}|{snap['artist']}|{snap['title']}"
        track_changed = key != self._track_key and bool(snap["title"])
        if track_changed:
            self._track_key = key
        if self.published:
            changed = {}
            if snap["state"] != old["state"]:
                changed["PlaybackStatus"] = self._status()
            if track_changed or snap["art"] != old["art"] or snap["album"] != old["album"]:
                changed["Metadata"] = self._metadata()
            if snap["source"] != old["source"]:
                changed.update({"CanGoNext": True, "CanGoPrevious": True, "Metadata": self._metadata()})
            if changed:
                self.PropertiesChanged(PLAYER, changed, [])
        if track_changed and snap["state"] == "Playing" and self.d.track_notifications:
            self._notify()
        return False

    def _set_published(self, on):
        try:
            if on:
                self.bus.request_name(BUS_NAME, dbus.bus.NAME_FLAG_DO_NOT_QUEUE)
            else:
                self.bus.release_name(BUS_NAME)
            self.published = on
        except Exception as e:
            self.d._log_event(f"MPRIS {'publish' if on else 'release'} failed: {e}")

    # ------------------------------------------------------------------ helpers
    def _status(self):
        st = self.snap["state"]
        return _s(st if st in ("Playing", "Paused") else "Stopped")

    def _metadata(self):
        sn = self.snap
        tid = hashlib.sha1(f"{sn['source']}|{sn['artist']}|{sn['title']}".encode()).hexdigest()[:16]
        md = {"mpris:trackid": dbus.ObjectPath(f"/org/mooheda/globalplayer/track/t{tid}"),
              "xesam:title": _s(sn["title"] or sn.get("station", "") or "Global Player")}
        if sn["artist"]:
            md["xesam:artist"] = dbus.Array([_s(sn["artist"])], signature="s")
        if sn["album"]:
            md["xesam:album"] = _s(sn["album"])
        if sn["art"]:
            md["mpris:artUrl"] = _s("file://" + sn["art"])
        return dbus.Dictionary(md, signature="sv")

    def _player_props(self):
        return {
            "PlaybackStatus": self._status(),
            "LoopStatus": _s("None"),
            "Rate": dbus.Double(1.0),
            "Shuffle": dbus.Boolean(False),
            "Metadata": self._metadata(),
            "Volume": dbus.Double(self.d.volume / 100.0),
            "Position": dbus.Int64(0),
            "MinimumRate": dbus.Double(1.0),
            "MaximumRate": dbus.Double(1.0),
            "CanGoNext": dbus.Boolean(True),
            "CanGoPrevious": dbus.Boolean(True),
            "CanPlay": dbus.Boolean(True),
            "CanPause": dbus.Boolean(True),
            "CanSeek": dbus.Boolean(False),
            "CanControl": dbus.Boolean(True),
        }

    def _root_props(self):
        return {
            "CanQuit": dbus.Boolean(False),
            "CanRaise": dbus.Boolean(bool(self.snap.get("raise"))),
            "HasTrackList": dbus.Boolean(False),
            "Identity": _s("Global Player"),
            "DesktopEntry": _s("org.mooheda.globalplayer"),
            "SupportedUriSchemes": dbus.Array([], signature="s"),
            "SupportedMimeTypes": dbus.Array([], signature="s"),
        }

    def _notify(self):
        sn = self.snap
        body = " — ".join(x for x in (sn["artist"], sn["album"] or sn.get("station", "")) if x)
        try:
            # Asynchronous: never block the daemon's main loop on the notification service
            obj = self.bus.get_object("org.freedesktop.Notifications", "/org/freedesktop/Notifications",
                                      introspect=False)
            iface = dbus.Interface(obj, "org.freedesktop.Notifications")
            hints = {"desktop-entry": _s("org.mooheda.globalplayer"),
                     "category": _s("x-kde.media"), "transient": dbus.Boolean(True)}
            if sn["art"] and os.path.exists(sn["art"]):
                hints["image-path"] = _s("file://" + sn["art"])

            def ok(nid):
                self._notify_id = int(nid)

            def err(e):
                self.d._log_event(f"Track notification failed: {e}")

            iface.Notify("Global Player", dbus.UInt32(self._notify_id), "media-playback-start",
                         sn["title"], body, dbus.Array([], signature="s"),
                         dbus.Dictionary(hints, signature="sv"), dbus.Int32(5000),
                         reply_handler=ok, error_handler=err, timeout=5)
        except Exception as e:
            self.d._log_event(f"Track notification failed: {e}")

    # ------------------------------------------------------------------ org.mpris.MediaPlayer2
    @dbus.service.method(ROOT)
    def Raise(self):
        self.d.mpris_raise()

    @dbus.service.method(ROOT)
    def Quit(self):
        pass

    # ------------------------------------------------------------------ ...Player
    @dbus.service.method(PLAYER)
    def Next(self):
        self.d.mpris_command("next")

    @dbus.service.method(PLAYER)
    def Previous(self):
        self.d.mpris_command("previous")

    @dbus.service.method(PLAYER)
    def Pause(self):
        self.d.mpris_command("pause")

    @dbus.service.method(PLAYER)
    def PlayPause(self):
        self.d.mpris_command("toggle")

    @dbus.service.method(PLAYER)
    def Stop(self):
        self.d.mpris_command("pause")

    @dbus.service.method(PLAYER)
    def Play(self):
        self.d.mpris_command("play")

    @dbus.service.method(PLAYER, in_signature="x")
    def Seek(self, offset):
        pass

    @dbus.service.method(PLAYER, in_signature="ox")
    def SetPosition(self, track_id, position):
        pass

    @dbus.service.method(PLAYER, in_signature="s")
    def OpenUri(self, uri):
        pass

    @dbus.service.signal(PLAYER, signature="x")
    def Seeked(self, position):
        pass

    # ------------------------------------------------------------------ properties
    @dbus.service.method(PROPS, in_signature="ss", out_signature="v")
    def Get(self, interface, prop):
        return self.GetAll(interface)[prop]

    @dbus.service.method(PROPS, in_signature="s", out_signature="a{sv}")
    def GetAll(self, interface):
        if interface == PLAYER:
            return self._player_props()
        if interface == ROOT:
            return self._root_props()
        raise dbus.exceptions.DBusException(f"No such interface {interface}",
                                            name="org.freedesktop.DBus.Error.InvalidArgs")

    @dbus.service.method(PROPS, in_signature="ssv")
    def Set(self, interface, prop, value):
        if interface == PLAYER and prop == "Volume":
            self.d.SetVolume(int(round(max(0.0, min(1.0, float(value))) * 100)))
            self.PropertiesChanged(PLAYER, {"Volume": dbus.Double(self.d.volume / 100.0)}, [])

    @dbus.service.signal(PROPS, signature="sa{sv}as")
    def PropertiesChanged(self, interface, changed, invalidated):
        pass
