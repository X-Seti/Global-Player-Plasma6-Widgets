# Global Player v3.6.0 - Plasma 6 Widget - X-Seti - Oct 17 2026

Internet radio player widget for KDE Plasma 6. Streams UK/EU/US radio via a background daemon using mpv and D-Bus.

---

Fixed Cover art in control panel UI, Added UV meters and can now play local files and other streaming urls

**Nov 2026:** VU meters now follow the real audio (all modes), the 2-channel meter is horizontal L/R with peak-hold, and Spotify / Deezer are available as service plugins.

## Quick Install

```bash
git clone https://github.com/X-Seti/Global-Player-Plasma6-Widgets.git
cd Global-Player-Plasma6-Widgets
chmod +x install.sh
./install.sh
```

Choose your Plasma version when prompted:

1. Automatic detection (recommended)
2. Plasma 5.x
3. Plasma 6.0-6.3
4. Plasma 6.4+
5. Plasma 6.6+ (development build)

Then choose a regional station preset.

---

## Updating an existing install

```bash
./update.sh                 # widget (plasma6_main_qml) + daemon, restarts only what changed
./update.sh 64              # use plasma6_4_main.qml instead (also 66, 60, 5)
./update.sh --daemon-only   # or --widget-only
./update.sh --dry-run       # show what would change
```

No prompts; keeps your installed `stations_static.json`. Use `install.sh` for first install or to change station preset.

---

## Development Reload

For testing changes without running the full installer:

```bash
./reload.sh 64   # deploy plasma6_4_main.qml (stable)
./reload.sh 66   # deploy plasma6_6_main.qml (development)
```

---

## Version Management

To update the version number across all files at once:

```bash
./set_version.sh 3.3.1
```

Updates: install.sh, uninstall.sh, metadata.json, metadata.desktop, plasma6_4_main.qml.

---

## Requirements

```bash
# Arch
sudo pacman -S mpv python-dbus python-gobject python-requests
# VU meters: parec (libpulse / pipewire-pulse) or pw-record (pipewire); numpy for real EQ bands
sudo pacman -S libpulse python-numpy

# Debian/Ubuntu
sudo apt install mpv python3-dbus python3-gi python3-requests

# Fedora
sudo dnf install mpv python3-dbus python3-gobject python3-requests
```

---

## Files

```
plasma6_4_main.qml          QML widget - Plasma 6.4+ stable
plasma6_6_main.qml          QML widget - Plasma 6.6 dev sandbox
plasma6_main_qml            QML widget - Plasma 6.0-6.3
plasma5_main_qml            QML widget - Plasma 5.x
install.sh                  Installer
reload.sh                   Fast dev deploy
set_version.sh              Version sync tool
uninstall.sh                Uninstaller
globalplayer-daemon/        Background daemon (mpv + D-Bus)
Global-Player-presets/      Regional station packages
org.mooheda.globalplayer/   Plasma metadata
support/                    Diagnostics and fix history
```

---

## VU meters

The daemon records the default output's monitor while the widget popup is open and something is playing,
so the meters show what you actually hear: radio, local media, Spotify or Deezer. It stops a few seconds
after the popup closes. Levels go to `$XDG_RUNTIME_DIR/gpd-levels.json`; the widget reads that file
rather than calling D-Bus 20 times a second. Without numpy the L/R levels are still real; EQ styles are
then shaped from L/R instead of FFT bands.

---

## Services (Spotify, Deezer, plugins)

The mode row shows a button per service plugin. Transport, now-playing, cover art and volume go over
MPRIS, so the service's own app must be running (pressing Play opens it if not):

- **Spotify**: official client, spotifyd, ncspot, spotify-player, psst, or open.spotify.com in a browser
  (needs plasma-browser-integration). For your playlists, create an app at
  developer.spotify.com, add redirect URI `http://127.0.0.1:8898/callback`, put the Client ID in
  `~/.config/globalplayer/config.json`, then press **Sign In** with Spotify selected.
  Starting a playlist via the Web API (when the client can't take it directly) needs Premium.
- **Deezer**: deezer-desktop (`dev.aunetx.deezer` flatpak) or deezer.com in a browser. The list shows
  Deezer charts plus your public playlists if you set your numeric `user_id`. Deezer has no third-party
  playback API, so picking a playlist opens it in the Deezer app or web player.

```json
{
  "services": {
    "spotify": { "client_id": "YOUR_SPOTIFY_CLIENT_ID" },
    "deezer":  { "user_id": "123456789" },
    "disabled": []
  }
}
```

**Writing a plugin:** drop a `.py` file in `~/.config/globalplayer/services/` that defines
`PLUGIN_CLASS`, a subclass of `services.MprisServicePlugin` (or `ServicePlugin`), then restart
`gpd.service`. Minimal example:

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

New D-Bus methods: `GetServices`, `SetActiveService(s)`, `ServiceCommand(s)`, `GetServiceItems`,
`PlayServiceItem(s)`, `ServiceSignIn`, `GetLevels`, `MeterKeepAlive`.

---

## Controls

Panel icon: left-click play/pause, right-click next station, scroll wheel previous/next, middle-click or hold to open widget.

---

## Troubleshooting

Daemon not running:
```bash
systemctl --user restart gpd.service
journalctl --user -u gpd.service -n 50
```

No stations loading:
```bash
qdbus org.mooheda.gpd /org/mooheda/gpd org.mooheda.gpd1.GetStations
```

Widget not appearing after install:
```bash
rm -rf ~/.cache/plasma* ~/.cache/plasmashell
kquitapp6 plasmashell && kstart6 plasmashell
```

Run full diagnostics:
```bash
./support/diagnose.sh
```

---

## TODO

- Artwork display - artworkPath not reliably returned by daemon for all stations
- Media player mode - currently stub only
- Favorite button - not wired to backend
- SetPlayDelay - not implemented in daemon
- Auto-detect Plasma 6.6 in installer (currently requires manual selection)

---

## Changelog

See support/FIX_SUMMARY.md

---

## License

GPL v3 - X-Seti (Mooheda)
