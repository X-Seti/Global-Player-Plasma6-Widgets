Name:           plasma6-applets-global-player
Version:        3.9.2
Release:        1%{?dist}
Summary:        Plasma 6 panel widget for radio, Deezer, Spotify and your own media

License:        GPL-3.0-only
URL:            https://x-seti.github.io/Global-Player-Plasma6-Widgets/
Source0:        https://github.com/X-Seti/Global-Player-Plasma6-Widgets/archive/refs/tags/v%{version}/Global-Player-Plasma6-Widgets-%{version}.tar.gz
BuildArch:      noarch

BuildRequires:  bash
BuildRequires:  systemd-rpm-macros

Requires:       plasma-workspace >= 6
Requires:       qt6-qtdeclarative
Requires:       qt6-qtmultimedia
Requires:       mpv
Requires:       python3
Requires:       python3-dbus
Requires:       python3-gobject
Requires:       python3-requests
Recommends:     python3-numpy
Recommends:     (pipewire-utils or pulseaudio-utils)
Suggests:       python3-pyqt6-webengine

%description
Global Player sits in the KDE Plasma 6 panel and plays internet radio, Deezer
(inside Global Player), Spotify (by controlling the Spotify app) and local
music, video, stream URLs and network cameras. Media keys, Plasma's media
controls, track notifications and real VU meters work across them.

After installing, add the widget to a panel and press "Set up service" in it,
or run: systemctl --user enable --now gpd.service

%prep
%autosetup -n Global-Player-Plasma6-Widgets-%{version}

%build
# nothing to build

%install
bash packaging/install-system.sh %{buildroot} %{_prefix}

%files
%license LICENSE
%doc README.md
%{_datadir}/plasma/plasmoids/org.mooheda.globalplayer/
%{_userunitdir}/gpd.service
%{_datadir}/icons/hicolor/scalable/apps/org.mooheda.globalplayer.svg

%changelog
* Mon Dec 28 2026 X-Seti (Mooheda) <keithvc1972.dev@gmail.com> - 3.9.2-1
- YouTube tab with a video pop-out; Deezer, Spotify and radio sign-in windows open again; no CPU use while idle; remembers the last station

* Sun Nov 29 2026 X-Seti (Mooheda) <keithvc1972.dev@gmail.com> - 3.9.1-1
- First RPM package: radio, Deezer, Spotify, media and cameras in one widget
- Offer "Restart service" when the widget was updated but the old service still runs
