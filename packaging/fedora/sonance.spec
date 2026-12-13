# Sonance Fedora .spec
#
# Build:
#   rpmbuild -ba packaging/fedora/sonance.spec
#
# Status: provided. Not yet built or published.

Name:    sonance
Version: 0.3.0
Release: 1%{?dist}
Summary: Premium Linux Audio Enhancement — independent PipeWire DSP enhancement

License: MIT
URL:     https://github.com/shanthaprasanth/sonance
Source0: %{name}-%{version}.tar.gz

BuildRequires: python3-devel, gcc
BuildRequires: python3-pyside6
Requires:    python3, python3-pyside6, easyeffects, lsp-plugins, calf
Requires:    pipewire, wireplumber, pipewire-pulse
Requires:    libnotify          # desktop notifications (optional)

%description
Sonance is a desktop audio enhancer for Linux systems that run PipeWire. It
generates an EasyEffects output preset from your chosen profile and equalizer
settings and routes audio through a 10-band equalizer, bass enhancer and peak
limiter. Volume and output-device control go to PipeWire through pactl and are
capped at 100 percent.

%prep
%setup -q

%build
g++ -O2 -o launcher/sonance launcher/sonance.cpp \
    $(python3-config --includes) \
    $(python3-config --ldflags --embed)

%install
install -d %{buildroot}%{_libdir}/sonance
cp -r main.py audio core ui profiles assets %{buildroot}%{_libdir}/sonance/

install -d %{buildroot}%{_libdir}/sonance/launcher
install -Dm755 launcher/sonance %{buildroot}%{_libdir}/sonance/launcher/sonance

# symlink on PATH -> launcher (launcher resolves main.py relative to itself)
install -d %{buildroot}%{_bindir}
ln -sf %{_libdir}/sonance/launcher/sonance %{buildroot}%{_bindir}/sonance

install -Dm644 sonance.desktop %{buildroot}%{_datadir}/applications/sonance.desktop
install -Dm644 assets/sonance.svg %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/sonance.svg

%files
%license LICENSE
%{_bindir}/sonance
%{_libdir}/sonance
%{_datadir}/applications/sonance.desktop
%{_datadir}/icons/hicolor/scalable/apps/sonance.svg

%changelog
* Sun Dec 13 2026 Sonance maintainer <maintainer@example.com> - 0.3.0-1
- Initial RPM packaging
