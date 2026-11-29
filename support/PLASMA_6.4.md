# Global Player - Plasma 6.4 Notes - X-Seti - Jun 2026 (D-Bus list updated Nov 2026, v3.9)

## What changed from Plasma 6.0

plasma_versions/plasma6_4_main.qml was written for Plasma 6.4+ systems. (Since Nov 2026 the current build is plasma_versions/plasma6_main_qml - see README.)

Key differences from the 6.0 file: Kirigami icons replace unicode symbols, ScrollView removed (not available in Plasma 6.4), ListView with clip used instead, D-Bus connection retry logic added, error banner added.

## D-Bus interface

Service: org.mooheda.gpd
Path: /org/mooheda/gpd
Interface: org.mooheda.gpd1

Methods available on the daemon (v3.9):

Radio and general
- GetState - JSON: state, station, logging, volume, notifications, service
- GetStations - JSON array of station name strings
- GetNowPlaying - JSON: station, artist, title, show, state, artworkPath, service (reports the active service when one is selected)
- Play (station name) - start playing named station (switches back to radio)
- Pause - pause/stop playback
- Resume - resume playback
- SetVolume (int) - volume 0-100 (goes to the active service when one is selected)
- GetVolume - current volume
- SetLogging (bool) - enable/disable logging to ~/globalplayer/gp.logs
- SetNotifications (string "true"/"false") - desktop notification on track change
- SignIn - globalplayer.com web login window

Services (Spotify, Deezer, user plugins)
- GetServices - JSON: {active, services: [{id, name, icon, available, running, canSignIn, signedIn, hint}]}
- SetActiveService (id) - "radio", "spotify", "deezer", ...
- ServiceCommand (cmd) - play | pause | toggle | stop | next | previous on the active service
- GetServiceItems - JSON: playlists/items of the active service
- PlayServiceItem (id) - start one of those items
- ServiceSignIn - sign in to the active service (Deezer: opens its window)

Media / Stream
- MediaRequest (base64 of URL-encoded JSON) - queue, .m3u8 playlists and cameras;
  ops: state, add, remove, move, clear, load, save, deletePlaylist, listPlaylists,
  cameras, saveCamera, deleteCamera, addCamera

VU meters
- MeterKeepAlive - keep monitor capture running (widget calls it every 2 s while the popup is open)
- GetLevels - JSON levels (the widget reads $XDG_RUNTIME_DIR/gpd-levels.json instead)

The daemon also publishes org.mpris.MediaPlayer2.globalplayer (media keys, Plasma media controls)
while radio or Deezer is the active source.

Not implemented in daemon (do not call): Ping, SetPlayDelay

## Testing D-Bus manually

```bash
# Check daemon is running
systemctl --user status gpd.service

# List stations
qdbus org.mooheda.gpd /org/mooheda/gpd org.mooheda.gpd1.GetStations

# Get state
qdbus org.mooheda.gpd /org/mooheda/gpd org.mooheda.gpd1.GetState

# Play a station
qdbus org.mooheda.gpd /org/mooheda/gpd org.mooheda.gpd1.Play "Capital UK"

# Get now playing
qdbus org.mooheda.gpd /org/mooheda/gpd org.mooheda.gpd1.GetNowPlaying

# Services
qdbus org.mooheda.gpd /org/mooheda/gpd org.mooheda.gpd1.GetServices
qdbus org.mooheda.gpd /org/mooheda/gpd org.mooheda.gpd1.SetActiveService deezer

# Media keys player
qdbus org.mpris.MediaPlayer2.globalplayer /org/mpris/MediaPlayer2 org.mpris.MediaPlayer2.Player.PlayPause
```

On Plasma 6 the command may be called `qdbus6`.

## Known issues

The connection test calls GetState (not a Ping method which does not exist). If GetState returns valid JSON the daemon is considered connected.

artworkPath in GetNowPlaying is only populated when the iTunes search finds a match for the current artist/title. Most stations will return an empty artworkPath.

## Plasma cache

If changes to main.qml are not picked up after support/reload.sh, clear the cache:

```bash
rm -rf ~/.cache/plasma* ~/.cache/plasmashell
support/reload.sh 64
```
