Global Player for KDE Plasma 6 - radio, Deezer, Spotify, YouTube and your own media in one panel widget, with media keys, notifications and real VU meters.

### Install - pick one
- **Any distribution:** KDE Store - right-click the panel > Add Widgets > Get New Widgets, search "Global Player" (https://store.kde.org/p/2383097), or install the `.plasmoid` below with `kpackagetool6 -t Plasma/Applet -i org.mooheda.globalplayer-3.9.2.plasmoid`. Then open the widget and press **Set up service**.
- **Arch / Garuda:** `sudo pacman -U plasma6-applets-global-player-3.9.2-1-any.pkg.tar.zst`
- **Debian 13+ / Ubuntu 25.04+:** `sudo apt install ./plasma6-applets-global-player_3.9.2_all.deb`
- **Fedora 40+:** `sudo dnf install ./plasma6-applets-global-player-3.9.2-1.noarch.rpm`

After installing a package: add the widget to the panel and press **Set up service** (or `systemctl --user enable --now gpd.service`).

### New in 3.9.2
- **YouTube** tab: search or paste a link, save videos, playlists and channels, and pop the video out into a small window of its own. No account needed.
- **Deezer, Spotify and the radio sign-in** open their windows again when the service started before the desktop; the Deezer window is no longer blank on ARM boards such as the Orange Pi.
- **Nothing used while idle:** the sound meters no longer redraw for ever once the popup has been opened, and the status check is far lighter.
- The **last played station** is remembered.

After updating, press **Restart service** in the widget.

Full change log: [support/FIX_SUMMARY.md](https://github.com/X-Seti/Global-Player-Plasma6-Widgets/blob/main/support/FIX_SUMMARY.md)
