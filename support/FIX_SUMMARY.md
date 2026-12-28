# Global Player - Change Log - X-Seti

---

## Dec 28 2026 - v3.9.2 - YouTube, sign-in windows, idle CPU

### Fixed
- The sound meters redrew 20 times a second for ever once the popup had been opened, even closed and
  with nothing playing (about 29% of a core on the Orange Pi). They now run only while on screen, and
  stop when the levels reach zero.
- The status check every few seconds started Python each time; it now uses busctl (about a tenth of
  the CPU), with Python as the fallback.
- `update.sh` also updates the daemon copy inside a KDE Store install; "Restart service" went back to the
  old one.
- The last played station is selected again after a restart. The daemon had saved it, but its answer
  arrived before the station list and was dropped.
- Theme sizes used a Plasma 5 name, so spacing, icon and font sizes were undefined.

- Deezer's window crashed, and Spotify and the radio Sign In opened nothing, when the service had
  started before the desktop: it didn't know the display. It now looks it up each time it opens a
  window (services/desktop.py).
- The Deezer window was blank on the Orange Pi: it now draws in software on ARM boards.
- Spotify: Sign In opens Spotify's login page in the browser (it only asked for a developer Client
  ID before, which is just for listing playlists), and the buttons control the web player in Brave,
  Chrome or Firefox without a browser extension.

### Added
- **Video pop-out**: YouTube shows a wide thumbnail; click it and the video opens in a small window
  of its own (video only, resizable, full screen works). A title bar button switches to the full page.
  YouTube's window keeps WebEngine's own browser name: with the plain Chrome one Deezer uses, YouTube
  sent only the first 60 seconds of each video.
- **YouTube tab** (services/youtube.py): search or paste a link, play / pause / next / previous /
  volume, title, channel and thumbnail, media keys. Save keeps videos, playlists and channels in the
  list; saved channels show their newest five videos. Plays in Global Player's own window (PyQt6
  WebEngine, as Deezer does); closed, the sound carries on. No account needed.

### Changed
- The cover art address is only set and logged when it changes, not at every status check.

---

## Nov 29 2026 - v3.9.1 - Restart after updates, distro packages

### Fixed
- After updating the widget from the KDE Store (or Discover), the old service kept running and
  there was no button to restart it - "Set up service" only showed while the service was down.
  The daemon now reports its version in GetState; when it differs from the widget's version the
  widget shows "Global Player was updated - Restart service". The widget's right-click menu also
  has "Set up / restart service" at all times.

### Files changed
- plasma6_main_qml - version check banner, right-click action, footer shows the real version
- globalplayer-daemon/gpd.py - VERSION, reported in GetState
- packaging/setup-daemon.sh - when installed from a distro package, enables the packaged
  /usr/lib/systemd/user/gpd.service (an old unit in ~/.config is kept as gpd.service.before-package)
- support/set_version.sh - also updates the daemon VERSION and the distro package versions

### Files added
- packaging/install-system.sh - one system-wide install layout shared by all distro packages
- packaging/arch/PKGBUILD, global-player.install - AUR package plasma6-applets-global-player
- packaging/rpm/plasma6-applets-global-player.spec, packaging/build-rpm.sh - Fedora/openSUSE
- packaging/debian/, packaging/build-deb.sh - Debian 13+/Ubuntu with Plasma 6

---

## Nov 29 2026 - v3.9 - Services, Media / Stream, media keys

### Files changed
- plasma6_main_qml (current build)
- globalplayer-daemon/gpd.py
- install.sh, README.md, support/FIX_SUMMARY.md, support/PLASMA_6.4.md, support/Orange_PI_Install.md
- org.mooheda.globalplayer/v5/metadata.desktop, v6/metadata.desktop, v6/metadata.json (new icon)

### Files added
- update.sh - non-interactive update from the repo; restarts only what changed; keeps your station list
- globalplayer-daemon/levels.py - real VU levels from the default output's monitor
- globalplayer-daemon/services/ - service plugin system: base.py, mpris.py, spotify.py, deezer.py, webclient.py
- globalplayer-daemon/webplayer.py - Deezer window (Qt WebEngine) with its own title bar
- globalplayer-daemon/mpris_server.py - media keys / Plasma media controls / track notifications
- globalplayer-daemon/media.py - Media / Stream queue, .m3u8 playlists, cameras
- globalplayer-daemon/icons/org.mooheda.globalplayer.svg - Global Player icon

### VU meters
VU meters didn't follow the sound: the widget polled a GetLevels D-Bus method the daemon never had. The daemon now captures the default output's monitor (parec / pw-record) while the popup is open and something plays, and writes levels to $XDG_RUNTIME_DIR/gpd-levels.json; the widget reads that file instead of spawning a D-Bus call 20 times a second. Works for radio, local media, Spotify and Deezer. Real FFT bands with numpy.
2-channel meter is now horizontal L/R bars with dB scale and peak-hold (other styles unchanged).

### Services
Service plugin system: built-in Spotify and Deezer, user plugins from ~/.config/globalplayer/services/. One mode button per service.
Spotify: control over MPRIS (official client, spotifyd, ncspot, spotify-player, psst, web player); playlists via Web API with your own Client ID (PKCE sign-in).
Deezer plays inside Global Player: Sign In opens Global Player's Deezer window straight on deezer.com's login (no Deezer app or external browser); login remembered; close hides it and keeps playing. Controls, now-playing, cover art and volume through deezer.com's player object (dzPlayer). Picking a playlist starts it; Play with nothing queued starts the last playlist.
Deezer window options: theme sync with Plasma, custom CSS (live reload), disable animations, disable hardware acceleration, developer tools; Global Player title bar (Back, Home, Reload, Quit, minimise/maximise/close) replaces the toolbar.

### Media keys, notifications
Daemon publishes org.mpris.MediaPlayer2.globalplayer for radio and Deezer: keyboard media keys, Plasma Media Player widget, lock screen, Raise for the Deezer window. Steps aside while Spotify is active.
Notifications tick-box (was a placeholder) now gives a desktop notification on track change.

### Media / Stream
Was audio-only with a single path box. Now Video / Browse / Playlist / Capture tabs; popup grows in this mode.
Video in the popup plus a pop-out window (fullscreen, Space, Esc).
Folder browser (Home / Music / Videos), add files or whole folders.
Playlists saved as standard .m3u8 in ~/Music/Playlists (open in VLC, mpv, Elisa); delete moves to the Trash. One Save button (asks for a name the first time); Save as only once the playlist has a file.
Network cameras (rtsp / http MJPEG) with user/password kept in KWallet, never in playlist files; local webcams detected automatically.
Requests to the daemon are base64 encoded so file names with quotes, $ or non-ASCII never break the command line.

### Fixes
Panel hover showed two tooltips; the small one covered the icon and said "Mode: Radio" on any source. Removed; Plasma's tooltip now shows track, album/show, source and status.
Media title showed URL codes (5%20Star%20-...) and ran off the popup; names decoded, long names wrap.
Recently Played time showed "14:02:51 Greenwich Mean Time"; now 14:02.
Service buttons were blank when the icon theme lacked the service icon; falls back to a music icon.
GetState "notifications" reported the radio sign-in cookie; now the notification setting.
Daemon could hang 25 s answering GetServices (it queried its own MPRIS player); fixed.
New Global Player icon for the widget, panel, Deezer window, notifications (installed to ~/.local/share/icons by install.sh / update.sh / the daemon, plus a hidden .desktop entry so KWin on Wayland shows it).

### KDE Store package
packaging/build-plasmoid.sh builds dist/org.mooheda.globalplayer-<version>.plasmoid: widget, bundled daemon (contents/code/daemon) and packaging/setup-daemon.sh.
New "Set up service" button in the widget's not-connected banner runs setup-daemon.sh: checks required/optional packages, shows the install command for pacman/apt/dnf/zypper with a Copy button, writes ~/.config/systemd/user/gpd.service pointing at the bundled daemon, enables and starts it, installs the icon. --check and --remove options.
Daemon reads ~/.config/globalplayer/stations_static.json first (overrides the bundled list).
metadata.json: description, Website and BugReportUrl fixed (Website pointed at a broken URL), License GPL-3.0.
Version set to 3.9.0 everywhere (was 3.3.0 in metadata/installer, 3.6 in the widget's start-up log).

### Repository tidy
Widget QML files moved to plasma_versions/ (installed ones) and plasma_versions/old/ (earlier experiments, not installed); install.sh and update.sh updated.
Dev tools and extra docs moved to support/: reload.sh, set_version.sh (both updated for the new paths), plasma_reset.sh, patchfile.py, hotkey_daemon.py, qdbus-wrapper.sh, Orange_PI_Install.md (was "Orange PI Install.md"), screenshot.
Removed the root copy of debug_files_script.sh (identical to support/) and the out-of-date tree.git listing.

### TODO
- Favorite button not wired to any backend
- SetPlayDelay not implemented in daemon
- Station artwork only when the iTunes lookup finds the track
- Installer auto-detect doesn't offer plasma6_main_qml
- Unplugged webcam in a playlist stops playback instead of skipping
- plasma5_main_qml notifications still use audio-headphones

---

## Jun 13 2026 - v3.3.0 - Plasma 6.6 Session

### Files changed
- plasma6_4_main.qml
- plasma6_6_main.qml (new - copy of 6.4, dev sandbox)
- install.sh (added option 5 for Plasma 6.6)
- reload.sh (new - fast dev deploy script, requires explicit 64|66 arg)
- set_version.sh (new - updates version in all files at once)
- README.md
- support/FIX_SUMMARY.md

### Fixes - plasma6_4_main.qml
Song list was offset right: nested ListView inside outer ListView removed, collapsed to single ListView.
Play without Refresh failing: playCurrent() now auto-calls refreshStations() if model empty, defers play via Qt.callLater.
Qt.callLater misuse: onExpandedChanged used Qt.callLater(fn, 500) - delay arg not supported in QML. Replaced with expandTimer (300ms).
White box over song list: song history Rectangle color was PlasmaCore.Theme.backgroundColor + opacity 0.8. Changed to transparent.
Artwork box invisible: complementaryBackgroundColor blended into theme. Changed to backgroundColor with highlightColor border.
Artwork box collapsing: RowLayout had no Layout.preferredHeight. Added preferredHeight and minimumHeight. Removed conflicting bare width/height vs Layout.* properties.
ComboBox breaking layout: textRole: "name" on plain string array caused ComboBox to render blank and collapse ColumnLayout. Removed textRole.
VU meter invisible: height set as bare property ignored by ColumnLayout. Added Layout.preferredHeight and Layout.minimumHeight.
fullRepresentation no real size: Layout.preferredWidth/Height ignored on desktop widget (no parent layout). Added bare width/height.
Unicode symbols: replaced all unicode transport/status symbols with Kirigami.Icon system icons.
Version label added: "Global Player v3.3" shown right-aligned in Recently Played header.

### TODO
- Artwork not showing in panel popup (artworkPath not returned by daemon in most cases)
- VU meter visibility still unconfirmed on all setups
- Artwork left panel still not visible in some Plasma configurations
- mediaMode not implemented (stub only)
- Favorite button not wired to any backend
- SetPlayDelay not implemented in daemon
- Song history station column alignment

---

## Oct 2025 - v3.2.3 - Plasma 6.4 Session

### Fixes
Plasma version detection failing: install.sh checked kquitapp5 before kquitapp6. Rewritten with multi-method detection using plasmashell --version first.
D-Bus connection silent failure: no feedback when daemon not running. Added 10-attempt startup timer, error banner, Retry button.
Station list not loading: stations loaded but not displayed. Fixed onNewData source name matching and JSON parse error handling.
QML imports: updated to current Plasma 6 standards.

### Files added
- diagnose.sh
- support/install_fixed.sh
- support/quick_fix.sh
- support/PLASMA_6.4.md

---

## Aug 2025 - v3.2.0 - Initial Plasma 6 port

Original plasma5_main_qml ported to Plasma 6. Basic D-Bus integration via Plasma5Support.DataSource. Regional station presets (UK, USA, Canada, Germany, Spain, Italy).
