# Global Player v3.9.2 - Plasma 6 Widget - X-Seti - Dec 28 2026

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

## What's new in 3.9.2 (Dec 2026)

- **YouTube** tab: search or paste a link, save videos, playlists and channels, pop the video out into its own window
- **Deezer**, **Spotify** and the radio sign-in open their windows again when the service started before the desktop
- **Nothing used while idle**: the sound meters used to redraw for ever once the popup had been opened
- The **last played station** is remembered

## What's new in 3.9.1 (Dec 2026)

- **Packages for Arch, Debian/Ubuntu and Fedora** (`packaging/`) - see [Install](#install)
- After a widget update (KDE Store, Discover or a package) the widget notices the old service is
  still running and shows **Restart service**; the widget's right-click menu always has
  **Set up / restart service**
- The footer shows the installed version

## What's new in 3.9 (Nov 2026)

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

Pick one way. Each installs the same widget and the same background service (`gpd.service`).

| Way | Best for | Updates |
|---|---|---|
| [KDE Store](#from-the-kde-store-get-new-widgets) | any distribution, no terminal | Discover / Get New Widgets |
| [Arch / Garuda package](#arch--garuda) | Arch-based systems | rebuild with `makepkg` (AUR soon) |
| [Debian / Ubuntu / Fedora package](#debian--ubuntu--fedora) | `.deb` / `.rpm` systems with Plasma 6 | install the new file |
| [From source](#from-source) | development, other Plasma versions | `./update.sh` |

Only use one at a time. A copy of the widget in your home folder
(`~/.local/share/plasma/plasmoids/org.mooheda.globalplayer/`, from the Store or from source) always
wins over a system package - remove it first with
`kpackagetool6 -t Plasma/Applet -r org.mooheda.globalplayer`.

### From the KDE Store (Get New Widgets)

Right-click the panel > **Add Widgets** > **Get New Widgets** > **Download New Plasma Widgets**,
search **Global Player** and install (store page: https://store.kde.org/p/2383097). Add it to the
panel, open it and press **Set up service** (once). If packages are missing it lists them with the
install command for your distribution (with a **Copy** button); install them and press
**Set up service** again.

After a widget update the popup shows **Global Player was updated - Restart service**; press it to
start the new service. The same is in the widget's right-click menu: **Set up / restart service**.

To remove the service later: `bash ~/.local/share/plasma/plasmoids/org.mooheda.globalplayer/contents/code/setup-daemon.sh --remove`

### Arch / Garuda

Package name `plasma6-applets-global-player`. It is not on the AUR yet (new AUR accounts are paused);
until then build it from this repo - `makepkg` downloads the tagged release and installs the
dependencies:

```bash
git clone https://github.com/X-Seti/Global-Player-Plasma6-Widgets.git
cd Global-Player-Plasma6-Widgets/packaging/arch
makepkg -si
```

Optional extras: `sudo pacman -S --needed python-numpy libpulse python-pyqt6-webengine qt6-multimedia-ffmpeg`
(EQ bands, VU meters on PulseAudio, Deezer, video and cameras).

### Debian / Ubuntu / Fedora

Needs Plasma 6: Debian 13 (trixie) or newer, Ubuntu 25.04 or newer, Fedora 40 or newer. Get the
`.deb` or `.rpm` from the [Releases page](https://github.com/X-Seti/Global-Player-Plasma6-Widgets/releases),
or build it yourself (see [Building the packages](#building-the-packages)), then:

```bash
sudo apt install ./plasma6-applets-global-player_3.9.2_all.deb          # Debian / Ubuntu
sudo dnf install ./plasma6-applets-global-player-3.9.2-1.noarch.rpm     # Fedora
```

Installing the file this way pulls in the dependencies. For Deezer also install PyQt6 WebEngine
(`python3-pyqt6.qtwebengine` / `python3-pyqt6-webengine`).

### After installing a package

Right-click the panel > **Add Widgets** > **Global Player**, open it and press **Set up service**
(or run `systemctl --user enable --now gpd.service`). After upgrading the package press
**Restart service** in the popup, or run `systemctl --user restart gpd.service`.

To remove: `systemctl --user disable --now gpd.service`, then `sudo pacman -R` / `sudo apt remove` /
`sudo dnf remove plasma6-applets-global-player`.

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
| 3 | `plasma_versions/plasma6_main_qml` | **current build (v3.9.2)** - everything in this README |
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

The KDE Store "Set up service" button and the distro packages take care of these. For a source
install:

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

### YouTube

Select **YouTube** and type in the box: words open YouTube's search in Global Player's window, a pasted
link plays. **Save** keeps the link, or what's playing, in the list; a saved channel also lists its
newest videos. Click the thumbnail to pop the video out into a small window of its own; the button in
its title bar switches between video only and the full page. Closing the window keeps the sound going (at the lowest picture quality).

- No account is needed. Google usually refuses to sign in inside other programs' windows, so
  subscriptions and private playlists aren't available; save the channels you want instead.
- The first time, YouTube may ask about cookies: the window opens by itself so you can answer.
- If the controls stop working after a change on YouTube's side, look in
  `~/.cache/globalplayer/webplayer-youtube.log`.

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
`GetLevels`, `MeterKeepAlive`; `SetNotifications` now switches track notifications. Added in
v3.9.1: `GetState` includes `"version"` (the daemon version; the widget offers **Restart service**
when it differs from its own).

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
  setup-daemon.sh           "Set up service" script bundled in the package (also used by distro packages)
  install-system.sh         System-wide install layout shared by all distro packages
  arch/                     PKGBUILD, .SRCINFO, global-player.install (AUR / makepkg)
  debian/                   Debian/Ubuntu packaging (copied to ./debian by build-deb.sh)
  rpm/                      plasma6-applets-global-player.spec (Fedora / openSUSE / Copr)
  build-deb.sh, build-rpm.sh  Build dist/*.deb, dist/*.rpm and the .src.rpm
  store/                    KDE Store icon and logo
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

Where things go:

| Installed by | Widget | Daemon | Service |
|---|---|---|---|
| `install.sh` / `update.sh` | `~/.local/share/plasma/plasmoids/org.mooheda.globalplayer/` | `~/globalplayer-daemon/` | `~/.config/systemd/user/gpd.service` |
| KDE Store | `~/.local/share/plasma/plasmoids/org.mooheda.globalplayer/` | `contents/code/daemon/` inside the widget | `~/.config/systemd/user/gpd.service` |
| Distro package | `/usr/share/plasma/plasmoids/org.mooheda.globalplayer/` | `contents/code/daemon/` inside the widget | `/usr/lib/systemd/user/gpd.service` |

When "Set up service" finds a packaged service it enables that one and moves an older
`~/.config/systemd/user/gpd.service` aside as `gpd.service.before-package`.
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

Old version still showing after an update: press **Restart service** in the popup (or right-click the
widget > **Set up / restart service**), then restart plasmashell (`plasmashell --replace &`). If it is
still old, a copy in `~/.local/share/plasma/plasmoids/org.mooheda.globalplayer/` is taking priority -
update it with `./update.sh`, or remove it with `kpackagetool6 -t Plasma/Applet -r org.mooheda.globalplayer`
when using a distro package.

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

1. Set the version everywhere (widget, daemon, installers, PKGBUILD, .spec, debian/changelog):
   `support/set_version.sh 3.9.2` - then add the RPM `%changelog` entry and describe the change in
   `packaging/debian/changelog` and `support/FIX_SUMMARY.md`
2. Commit, push and tag: `git tag v3.9.2 && git push origin v3.9.2`
3. Build the packages (see below) into `dist/`
4. Test: `kpackagetool6 -t Plasma/Applet -u dist/org.mooheda.globalplayer-*.plasmoid` (`-i` for a first
   install), restart plasmashell - the popup should offer **Restart service**; press it
5. KDE Store: https://store.kde.org/p/2383097 > Edit product > Files - add the new `.plasmoid` and set the
   version, so existing users are offered the update
6. AUR (after the tag exists): in `packaging/arch` run `updpkgsums && makepkg --printsrcinfo > .SRCINFO`,
   test with `makepkg -si`, then copy `PKGBUILD`, `.SRCINFO` and `global-player.install` into your AUR
   clone (`ssh://aur@aur.archlinux.org/plasma6-applets-global-player.git`), commit and `git push origin master`
7. GitHub: Releases > Draft a new release for the tag, attach the `.plasmoid`, `.deb` and `.rpm`
8. Fedora Copr (optional): upload the `.src.rpm` to the Copr project and rebuild
9. Web page: the site in `docs/` is served by GitHub Pages (Settings > Pages > Deploy from a branch >
   `main` / `/docs`). Add screenshots to `docs/screenshots/` and list them in the `SCREENSHOTS` array at
   the bottom of `docs/index.html`.

### Building the packages

```bash
packaging/build-plasmoid.sh   # dist/org.mooheda.globalplayer-<version>.plasmoid      (needs python3)
packaging/build-deb.sh        # dist/plasma6-applets-global-player_<version>_all.deb   (needs dpkg-dev, debhelper)
packaging/build-rpm.sh        # dist/plasma6-applets-global-player-<version>-1.noarch.rpm + .src.rpm
                              #   (needs rpm-build; on Arch: sudo pacman -S rpm-tools)
cd packaging/arch && makepkg  # Arch package from the tagged release
```

The `.deb` and `.rpm` are built from the files in your checkout; the Arch package downloads the tagged
release, so tag first. All of them install the same layout (`packaging/install-system.sh`): the widget
in `/usr/share/plasma/plasmoids/org.mooheda.globalplayer/` with the daemon inside it, the user service
`/usr/lib/systemd/user/gpd.service` and the icon. The service is not switched on for every user - each
user presses **Set up service** (or runs `systemctl --user enable --now gpd.service`).

The `.plasmoid` contains the widget, the daemon (`contents/code/daemon/`) and `setup-daemon.sh`, which
registers `~/.config/systemd/user/gpd.service` pointing at that bundled daemon. A station list of your
own goes in `~/.config/globalplayer/stations_static.json` (it overrides the bundled UK list).

---

## Changelog

See [support/FIX_SUMMARY.md](support/FIX_SUMMARY.md)

## License

GPL v3 - X-Seti (Mooheda)
