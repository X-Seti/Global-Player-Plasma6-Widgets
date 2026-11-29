# Global Player v3.9 - Plasma 6 Widget - X-Seti - Nov 29 2026

A KDE Plasma 6 panel widget and background daemon for:

- **Radio** - UK/EU/US stations (Global and others) through mpv
- **Deezer** - played inside Global Player (signs in on deezer.com, no Deezer app needed)
- **Spotify** - controls the Spotify app (or spotifyd, ncspot, or the web player)
- **Media / Stream** - local music and video (MP3, FLAC, MP4, MKV, ...), stream URLs,
  `.m3u8` playlists, network (RTSP/CCTV) cameras and webcams

Media keys, Plasma's media controls, track notifications and real VU meters work across them.

**Web page:** https://x-seti.github.io/Global-Player-Plasma6-Widgets/

![Global Player 3.9](docs/screenshots/global-player-3.9.png)

---

## What's new (Nov 2026)

- **Media / Stream** mode rebuilt: Video, Browse, Playlist and Capture tabs, pop-out video window,
  `.m3u8` playlists, network cameras and webcams
- **Deezer** plays inside Global Player, in its own window with a Global Player title bar
- **Spotify** and **Deezer** as service plugins; write your own for other services
- **Media keys / Plasma media controls** and **track-change notifications**
- **VU meters** follow the real audio; the 2-channel meter is horizontal with peak-hold
- New Global Player icon; `update.sh` for quick updates

Full details: [support/FIX_SUMMARY.md](support/FIX_SUMMARY.md)

---

## Install

### From the KDE Store (Get New Widgets)

Right-click the panel > **Add Widgets** > **Get New Widgets** > **Download New Plasma Widgets**,
search **Global Player** and install. Add it to the panel, open it and press **Set up service**
(once). If packages are missing it lists them with the install command for your distribution (with a
**Copy** button); install them and press **Set up service** again. After a widget update from the
Store, press **Set up service** again to restart the updated service.

To remove the service later: `bash ~/.local/share/plasma/plasmoids/org.mooheda.globalplayer/contents/code/setup-daemon.sh --remove`

### From source

```bash
git clone https://github.com/X-Seti/Global-Player-Plasma6-Widgets.git
cd Global-Player-Plasma6-Widgets
chmod +x install.sh update.sh
./install.sh
```

The installer asks for your Plasma version and a regional station preset.

| Choice | QML installed | Notes |
|---|---|---|
| 1 | detected automatically | picks the 6.4 or 6.0 layout |
| 2 | `plasma_versions/plasma5_main_qml` | Plasma 5 |
| 3 | `plasma_versions/plasma6_main_qml` | **current build (v3.9)** - everything in this README |
| 4 | `plasma_versions/plasma6_4_main.qml` | older Plasma 6.4 layout (radio only) |
| 5 | `plasma_versions/plasma6_6_main.qml` | older Plasma 6.6 sandbox (radio only) |

Then right-click the panel > **Add Widgets** > **Global Player**.

## Update an existing install

```bash
./update.sh                 # widget (plasma6_main_qml) + daemon; restarts only what changed
./update.sh 64              # use plasma6_4_main.qml instead (also 66, 60, 5)
./update.sh --daemon-only   # or --widget-only
./update.sh --dry-run       # show what would change
```

No prompts, and your installed station list (`stations_static.json`) is kept. Use `install.sh` for a
first install or to change the station preset. If the Deezer window is open, click **Quit** in its
title bar after updating so it restarts with the new code.

## Requirements

```bash
# Arch / Garuda
sudo pacman -S mpv python-dbus python-gobject python-requests rsync
sudo pacman -S libpulse python-numpy                         # VU meters (parec) + EQ bands
sudo pacman -S qt6-multimedia-ffmpeg python-pyqt6-webengine  # video/cameras + Deezer window

# Debian / Ubuntu
sudo apt install mpv python3-dbus python3-gi python3-requests rsync pulseaudio-utils python3-numpy

# Fedora
sudo dnf install mpv python3-dbus python3-gobject python3-requests rsync pulseaudio-utils python3-numpy
```

On Debian/Ubuntu/Fedora also install your distribution's Qt 6 Multimedia QML module with its FFmpeg
backend (video, RTSP cameras) and PyQt6 WebEngine (Deezer window).

Optional: `kwalletcli` or `kwallet-query`, to keep camera passwords and Spotify sign-in in KWallet
(otherwise they go in a private file in `~/.config/globalplayer/`).

---

## Using it

### Panel icon

Left-click play/pause, right-click next station/track, scroll wheel previous/next, middle-click or
press-and-hold to open. Hovering shows the current track, source and status.

### Radio

Pick a station from the list. **Sign In** logs in to globalplayer.com; **Logging** writes played
tracks to `~/globalplayer/gp.logs`.

### Media / Stream

Click **Media / Stream**. The popup grows and shows four tabs:

- **Video** - MP4/MKV and camera pictures. **Pop out** opens a resizable window
  (double-click, F or F11 fullscreen, Space play/pause, Esc leaves fullscreen / closes).
- **Browse** - Home / Music / Videos. Click a song or video to play it, a folder to open it, a
  playlist to load it; **+** adds to the playlist; **Add folder** adds everything inside, sub-folders too.
- **Playlist** - click to play, reorder, remove, repeat. New / Save / Delete (moves the file to the
  Trash); Save asks for a name the first time, and Save as appears once the playlist has a file. Playlists are standard `.m3u8` files in `~/Music/Playlists` (config `playlistDir`), so
  VLC, mpv and Elisa can open them too.
- **Capture** - webcams on this computer are listed automatically. **Add camera** takes a name,
  `rtsp://` or `http://` (MJPEG) URL, user and password, with a **Test** button. Passwords are kept in
  KWallet (or a private file), never in playlist files: a camera in a playlist is saved by its URL
  without the password and gets it back when the playlist is loaded.

The path/URL box above the tabs takes a file, folder or stream URL (**Play** adds and plays, **+** adds).
Previous / Next step through the playlist, and it moves on by itself when a file ends.

### Deezer

Select **Deezer** and press **Sign In**: Global Player's Deezer window opens on Deezer's login page.
Use email and password; Google/Apple/Facebook logins often refuse embedded browsers. The login is
remembered in `~/.local/share/globalplayer/web/deezer`, so after that Play just works and the button
becomes **Show Deezer**.

- Pick a playlist from the list to start it; Play with nothing queued starts the last one you picked.
- The list shows Deezer charts, plus your public playlists if you set your numeric `user_id`
  (the number in `https://www.deezer.com/profile/<id>`).
- The window has Global Player's own title bar: Back, Home, Reload, Quit (stops playback),
  minimise, maximise, close. **Close keeps the music playing** in the background.
- Deezer isn't issuing API keys to individual developers, so Global Player drives deezer.com's own
  web player (its internal `dzPlayer` object). If Deezer changes its web player the controls may need
  updating; check `~/.cache/globalplayer/webplayer-deezer.log`.
- `"mode": "mpris"` switches back to controlling the Deezer desktop app or a deezer.com browser tab.

Window options in `~/.config/globalplayer/config.json` (Quit the Deezer window, then Play, to apply):

| Option | What it does |
|---|---|
| `theme` | `sync` follows Plasma light/dark (default), or `dark` / `light`; `site` leaves it to Deezer |
| `customCss` | CSS file injected into Deezer's page, re-applied live when you save it (default `~/.config/globalplayer/deezer.css` if it exists) |
| `disableAnimations` | Turns off animations and transitions |
| `disableHardwareAcceleration` | Runs the window without the GPU, for driver problems |
| `devtools` | F12 / Ctrl+Shift+I and a title-bar button open the web inspector |

### Spotify

Works with the official client, spotifyd, ncspot, spotify-player, psst, or open.spotify.com in a
browser (needs plasma-browser-integration). Play/pause, next/previous, now-playing, cover art and
volume go through the Spotify app; pressing Play opens it if it isn't running.

To list your playlists: create an app at developer.spotify.com, add redirect URI
`http://127.0.0.1:8898/callback`, put the Client ID in `config.json`, then press **Sign In** with
Spotify selected (PKCE, so no client secret is stored). Starting a playlist through the Web API, when
the client can't take it directly, needs Premium.

### Configuration

`~/.config/globalplayer/config.json`:

```json
{
  "services": {
    "spotify": { "client_id": "YOUR_SPOTIFY_CLIENT_ID" },
    "deezer":  {
      "user_id": "123456789",
      "mode": "web",
      "theme": "sync",
      "customCss": "~/.config/globalplayer/deezer.css",
      "disableAnimations": false,
      "disableHardwareAcceleration": false,
      "devtools": false
    },
    "disabled": []
  },
  "playlistDir": "~/Music/Playlists"
}
```

`"disabled": ["spotify"]` hides a service.

---

## Media keys, Plasma media controls, notifications

The daemon registers Global Player as a media player (`org.mpris.MediaPlayer2.globalplayer`) while
radio or Deezer is the active source. Keyboard media keys, Plasma's Media Player widget and the lock
screen then control it: play/pause, next/previous (station on radio), volume, track and cover art;
"Raise" brings up the Deezer window. While Spotify is active it steps aside, because the Spotify app
registers its own player.

Tick **Notifications** in the widget for a desktop notification when the track changes (radio and Deezer).

## VU meters

While the popup is open and something is playing, the daemon records the default output's monitor
(`parec`, or `pw-record`), so the meters show what you actually hear: radio, local media, Spotify or
Deezer. Capture stops a few seconds after the popup closes. Levels go to
`$XDG_RUNTIME_DIR/gpd-levels.json`, which the widget reads directly. Without numpy the L/R levels are
still real; the EQ styles are then shaped from L/R instead of FFT bands.

---

## Writing a service plugin

Drop a `.py` file in `~/.config/globalplayer/services/` that defines `PLUGIN_CLASS`, a subclass of
`services.MprisServicePlugin` (or `ServicePlugin`), then restart `gpd.service`:

```python
from services import MprisServicePlugin

class Tidal(MprisServicePlugin):
    id = "tidal"; name = "Tidal"; icon = "audio-x-generic"
    description = "Control tidal-hifi"
    mpris_names = ("tidal-hifi",)
    url_matches = ("listen.tidal.com",)
    launch_commands = (["tidal-hifi"],)

PLUGIN_CLASS = Tidal
```

A plugin with the same `id` as a built-in one replaces it.

## D-Bus interface

Service `org.mooheda.gpd`, path `/org/mooheda/gpd`, interface `org.mooheda.gpd1`. Full list in
[support/PLASMA_6.4.md](support/PLASMA_6.4.md). Added in v3.9: `GetServices`, `SetActiveService(s)`,
`ServiceCommand(s)`, `GetServiceItems`, `PlayServiceItem(s)`, `ServiceSignIn`, `MediaRequest(s)`,
`GetLevels`, `MeterKeepAlive`; `SetNotifications` now switches track notifications.

---

## Files

```
install.sh                  Installer (first install, station preset)
update.sh                   Quick update from the repo, no prompts
uninstall.sh                Uninstaller
gpd.service                 systemd --user unit for the daemon
plasma_versions/
  plasma6_main_qml          Widget - current build (v3.9)
  plasma6_4_main.qml        Widget - older Plasma 6.4 layout
  plasma6_6_main.qml        Widget - older Plasma 6.6 sandbox
  plasma5_main_qml          Widget - Plasma 5
  old/                      Earlier experiments, not installed
globalplayer-daemon/
  gpd.py                    D-Bus daemon (radio, services, media, MPRIS)
  playback_mpv.py           mpv control
  levels.py                 VU meter capture
  media.py                  Media / Stream: playlist queue, .m3u8, cameras
  mpris_server.py           Media keys / Plasma media controls / notifications
  webplayer.py              Deezer window (Qt WebEngine)
  services/                 Service plugins: spotify.py, deezer.py, base, MPRIS helper
  icons/                    Global Player icon
Global-Player-presets/      Regional station packages
org.mooheda.globalplayer/   Plasma metadata
docs/                       Project web page (GitHub Pages): index.html, screenshots/, social-preview.png
packaging/
  build-plasmoid.sh         Builds the KDE Store package (dist/*.plasmoid)
  setup-daemon.sh           "Set up service" script bundled in the package
support/
  FIX_SUMMARY.md            Change log
  PLASMA_6.4.md             D-Bus interface and testing notes
  Orange_PI_Install.md      ARM / no-qdbus notes (qdbus-wrapper.sh)
  reload.sh                 Dev deploy for plasma6_4 / plasma6_6 only
  set_version.sh            Version sync tool
  diagnose.sh               Diagnostics
  hotkey_daemon.py          Global hotkeys (optional)
  plasma_reset.sh, patchfile.py, install_fixed.sh, quick_fix.sh   older helper scripts
```

Installed to `~/.local/share/plasma/plasmoids/org.mooheda.globalplayer/` (widget),
`~/globalplayer-daemon/` (daemon) and `~/.config/systemd/user/gpd.service`.
Data: `~/.config/globalplayer/` (config, secrets), `~/.cache/globalplayer/` (artwork, Deezer log,
playlist queue), `~/.local/share/globalplayer/web/` (Deezer login), `~/Music/Playlists/`.

---

## Troubleshooting

Daemon not running:
```bash
systemctl --user restart gpd.service
journalctl --user -u gpd.service -n 50
tail ~/globalplayer/gp.logs
```

No stations loading:
```bash
qdbus6 org.mooheda.gpd /org/mooheda/gpd org.mooheda.gpd1.GetStations
```

Meters flat: check that `ls -l $XDG_RUNTIME_DIR/gpd-levels.json` keeps updating while playing with
the popup open; install `libpulse` (for `parec`).

No video, or an RTSP camera won't play: install `qt6-multimedia-ffmpeg`, then restart plasmashell.

Deezer controls not responding: see `~/.cache/globalplayer/webplayer-deezer.log`; Quit the Deezer
window and press Play to restart it.

Widget not appearing after install:
```bash
rm -rf ~/.cache/plasma* ~/.cache/plasmashell
kquitapp6 plasmashell && kstart plasmashell
```

Full diagnostics: `./support/diagnose.sh`

---

## TODO

- Station artwork: `artworkPath` is only filled when the iTunes lookup finds the track
- Favorite button not wired to the daemon
- `SetPlayDelay` not implemented in the daemon (the delay slider does nothing yet)
- Installer: auto-detect should offer the current build (`plasma6_main_qml`) for Plasma 6.4+
- A webcam in a playlist that isn't plugged in stops playback there instead of skipping
- `plasma5_main_qml` notifications still use the `audio-headphones` icon

---

## Releasing

1. Set the version everywhere: `support/set_version.sh 3.9.1`
2. Build the KDE Store package: `packaging/build-plasmoid.sh` -> `dist/org.mooheda.globalplayer-<version>.plasmoid`
3. Test it: `kpackagetool6 -t Plasma/Applet -u dist/org.mooheda.globalplayer-*.plasmoid` (`-i` for a first install),
   restart plasmashell, press **Set up service**
4. Tag the release: `git tag v3.9.1 && git push origin v3.9.1`
5. Web page: the site in `docs/` is served by GitHub Pages (Settings > Pages > Deploy from a branch >
   `main` / `/docs`). Add screenshots to `docs/screenshots/` and list them in the `SCREENSHOTS` array at
   the bottom of `docs/index.html`.
6. Upload the `.plasmoid` at https://store.kde.org (Add product > Plasma 6 Widgets; for updates, add a
   new file to the existing product)

The package contains the widget, the daemon (`contents/code/daemon/`) and `setup-daemon.sh`, which
registers `~/.config/systemd/user/gpd.service` pointing at that bundled daemon. A station list of your
own goes in `~/.config/globalplayer/stations_static.json` (it overrides the bundled UK list).

---

## Changelog

See [support/FIX_SUMMARY.md](support/FIX_SUMMARY.md)

## License

GPL v3 - X-Seti (Mooheda)
