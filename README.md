# Sonance

Premium Linux Audio Enhancement

Independent PipeWire DSP enhancement for Linux, built on EasyEffects, LSP and
Calf plugins, PipeWire and WirePlumber. Not affiliated with or endorsed by
Dolby.

**App ID:** `sonance` · **Version:** 0.3.0 · **Platform:** Linux (PipeWire)

---

## What Sonance does

Sonance is a desktop audio enhancer for Linux systems that run PipeWire. It
generates an EasyEffects output preset from your chosen profile and equalizer
settings, loads it into the EasyEffects service, and routes your audio through
a 10-band equalizer, bass enhancer and peak limiter. Volume and output-device
control go straight to PipeWire through `pactl`, so Sonance never amplifies the
hardware sink beyond 100 %.

It is a standalone application with a native Qt interface — not a plugin, not a
web wrapper, and not a replacement for your sound server.

---

## Screenshots

Real screenshots of Sonance 0.3.0, taken from the actual application (dark
theme):

| ![Home](docs/screenshots/home.png) | ![Equalizer](docs/screenshots/equalizer.png) |
| :---: | :---: |
| **Home** — enhancement toggle and current setup | **Equalizer** — 10-band EQ and tone controls |
| ![Effects](docs/screenshots/effects.png) | ![Profiles](docs/screenshots/profiles.png) |
| **Effects** — the processing chain that actually runs | **Profiles** — built-in profiles and user presets |
| ![Output](docs/screenshots/output.png) | ![Settings](docs/screenshots/settings.png) |
| **Output** — output device and master volume | **Settings** — appearance, behaviour, startup and storage |

---

## Features

- **10-band parametric equalizer** — 31 Hz to 16 kHz, ±12 dB per band, with an
  anti-clipping preamp and a peak limiter at the end of the chain.
- **Tone controls** — Bass, Midrange and Treble sliders that shape the EQ curve
  like a classic amplifier tone stack.
- **Built-in profiles** — Music, Movie, Gaming and Voice, each with a shipped
  curve that is read-only and always restorable.
- **User presets** — Save, rename, duplicate, export and import your own tone +
  EQ curves as JSON preset files.
- **Effects page** — Shows only the processing the installed EasyEffects graph
  actually runs (equalizer, bass enhancer, limiter). Unsupported effects are
  deliberately omitted rather than shown as dead switches.
- **Themes** — Dark, Light and Follow system, applied live without restarting.
  Follow system reads the desktop colour scheme through Qt's platform theme on
  Wayland and X11.
- **Output & volume** — Pick the PipeWire output device, adjust master volume
  (capped at 100 %), mute/unmute.
- **PipeWire + EasyEffects integration** — Reads sink state via `pactl`,
  generates EasyEffects presets, starts/stops the EasyEffects service, and
  toggles bypass through the official `easyeffects` CLI.
- **Autostart** — Optional freedesktop autostart entry so Sonance opens at login.
- **Desktop notifications** — Best-effort notifications via `notify-send`
  (requires `libnotify`).
- **Keyboard shortcuts** — Ctrl+1…6 (pages), Ctrl+E (enhancement), Ctrl+M
  (mute), Ctrl+R (refresh devices), Ctrl+S (save preset), Ctrl+T (theme),
  Ctrl+Q (quit).
- **Native launcher** — A small compiled C++ launcher (`launcher/sonance`)
  starts the Python application and is relocatable (no hardcoded install path).
- **Wayland support** — Runs under Qt's Wayland platform plugin; theme follows
  the compositor colour scheme.

---

## Dark and Light theme

Sonance ships two hand-tuned palettes (dark and light) plus a "Follow system"
mode that mirrors the desktop colour scheme. The theme changes live — no
restart needed — and is remembered across launches. There is no backdrop blur;
depth comes from layered translucent painting.

---

## Equalizer

Ten parametric bell filters from 31 Hz to 16 kHz (±12 dB), an anti-clipping
preamp, and an LSP peak limiter at −1 dB. Tone controls (Bass / Midrange /
Treble) add offsets to the EQ bands. Built-in EQ presets: Flat, Bass Boost,
Vocal and Treble Boost.

---

## Audio effects — what is actually available

Sonance generates an EasyEffects preset with exactly three processing stages:

1. **10-band equalizer** (LSP `para_equalizer`)
2. **Harmonic bass enhancer** (Calf `BassEnhancer`, active only when Bass tone
   is above 0 dB)
3. **Peak limiter** (LSP `limiter`, threshold −1 dB)

The following effects are **not** implemented in Sonance's preset generator
and are intentionally not exposed: compressor, stereo widening, noise
reduction, noise gate, reverb and voice enhancement. The Effects page states
this explicitly so you never see a switch that does nothing.

Processing requires EasyEffects **and** its LV2 plugins (`lsp-plugins` and
`calf`). Volume and device controls work even when EasyEffects is absent.

---

## Profiles and preset management

**Built-in profiles** (read-only):

| Profile | Character |
|---------|-----------|
| Music | Warm lows, gentle presence and airy highs for everyday listening. |
| Movie | Deep bass and clear dialogue for film and video. |
| Gaming | Boosted mids and highs for footsteps, cues and positional clarity. |
| Voice | Cuts boom and rumble, emphasises speech intelligibility. |

Built-in profiles always keep their shipped curve and can be restored at any
time.

**User presets** store a complete tone + EQ curve. You can save the current
state, rename, duplicate, delete, export to a `.json` file and import
presets written by others. Imports are validated and clamped to the supported
ranges before they are applied.

---

## PipeWire and EasyEffects integration

Sonance talks to PipeWire's PulseAudio compatibility layer (`pactl`) for sink
enumeration, default-sink selection, volume and mute. EasyEffects runs as a
headless service, creates the virtual `easyeffects_sink`, and applies the
generated preset through the `easyeffects -l` CLI. WirePlumber routes
application streams through the virtual sink.

Sonance does **not** bundle or install PipeWire, EasyEffects or WirePlumber —
those are system services you install through your distribution. See
[Dependencies](#dependencies).

---

## Supported desktop environments

Sonance is a Qt application and runs on any desktop that provides PipeWire and
a Qt platform plugin, including GNOME, KDE Plasma, Sway, Hyprland and other
Wayland or X11 desktops. Theme following works wherever Qt can read the desktop
colour scheme. Specific desktop environments have **not** been individually
certified.

---

## Linux distribution compatibility

Sonance is written in Python 3 with PySide6 and calls common Linux audio tools.
It is distribution-independent in source form. Packaging is provided or planned
as follows (see [Installation](#installation) for status):

| Distribution | Packaging | Status |
|--------------|-----------|--------|
| Distribution-independent | AppImage | Built in CI (see Releases) |
| Flathub / Flatpak | Flatpak manifest | Manifest provided; not yet published to Flathub |
| Arch Linux / CachyOS | PKGBUILD (AUR-ready) | Provided; not yet in the AUR |
| Debian / Ubuntu | `.deb` | Planned — not yet built/validated |
| Fedora | `.rpm` / `.spec` | Planned — not yet built/validated |
| openSUSE | RPM | Planned — not yet built/validated |

**Do not assume a package is available for your distribution until it appears
in the GitHub Releases page or a community repository.**

---

## Installation

### Option 1 — User-local install script (recommended, no root required)

This is the simplest way to install Sonance on any Linux distribution. It
installs to your home directory (`~/.local`) and requires no root access.

```bash
# 1. Clone the repository
git clone https://github.com/shanthaprasanth/sonance.git
cd sonance

# 2. Run the installer
./install.sh
```

The installer:

- Copies the application to `~/.local/share/sonance/`
- Builds and installs the `sonance` command to `~/.local/bin/sonance` (on PATH)
- Installs the desktop entry to `~/.local/share/applications/sonance.desktop`
- Installs the icon to `~/.local/share/icons/hicolor/scalable/apps/sonance.svg`
- Checks for required dependencies (PySide6, easyeffects, pactl)
- Is safe to run more than once
- Never touches user settings or presets

After installation:

```bash
# Launch from any terminal, any directory:
sonance

# Launch from your desktop environment's application menu:
# Look for "Sonance" under Audio & Video
```

To uninstall:

```bash
./uninstall.sh
```

User settings and presets under `~/.config/aegis-audio/` are preserved by the
uninstaller.

> If `sonance` is not found in a new terminal, open a new shell or add
> `export PATH="$HOME/.local/bin:$PATH"` to your `~/.bashrc` or `~/.zshrc`.

### Option 2 — AppImage (distribution-independent, no installation)

Download the latest `sonance-<version>-x86_64.AppImage` from the
[Releases](https://github.com/shanthaprasanth/sonance/releases) page.

```bash
chmod +x sonance-*.AppImage
./sonance-*.AppImage
```

No installation, compilation or Python setup is required. The AppImage bundles
the Python runtime and Qt libraries. It does **not** bundle PipeWire,
EasyEffects or WirePlumber — those must be installed on your system first
(see [Dependencies](#dependencies)).

> AppImage packages are built in CI but **not yet published**. Check the
> Releases page for availability.

### Option 3 — Flatpak

The repository ships `org.sonance.Sonance.yml`, a Flatpak manifest. Build and
install locally:

```bash
flatpak-builder --install --user --force-clean builddir org.sonance.Sonance.yml
flatpak run org.sonance.Sonance
```

The Flatpak sandbox gives the application access to the session PipeWire socket
and the user's EasyEffects configuration only; it does not claim system-level
audio privileges.

> Flatpak packages are **not yet published to Flathub**. Use the manifest to
> build locally, or wait for the Flathub submission.

### Option 4 — Arch Linux / CachyOS (PKGBUILD)

The `packaging/arch/PKGBUILD` builds Sonance from source and installs the
native launcher, Python package, desktop file and icon. The `sonance` command
is installed to `/usr/bin/sonance` and the desktop entry to
`/usr/share/applications/sonance.desktop`.

```bash
# Build and install with makepkg
cd packaging/arch
makepkg -si
```

Dependencies are declared in the PKGBUILD (`python-pyside6`, `easyeffects`,
`lsp-plugins`, `calf`, `pipewire`, `wireplumber`).

This is AUR-ready structure but is **not yet published to the AUR**.

### Option 5 — Debian / Ubuntu (.deb)

Planned. No validated `.deb` is available yet. Packaging files are in
`packaging/debian/`. When a `.deb` is released, install with:

```bash
sudo apt install ./sonance_<version>_amd64.deb
```

### Option 6 — Fedora / openSUSE (.rpm)

Planned. No validated RPM is available yet. Packaging files are in
`packaging/fedora/`. When an RPM is released, install with `dnf` (Fedora) or
`zypper` (openSUSE) respectively.

---

## Developer installation

Clone the repository and run directly from source (no installation required):

```bash
git clone https://github.com/shanthaprasanth/sonance.git
cd sonance
QT_QPA_PLATFORM=offscreen python3 main.py   # headless test
python3 main.py                              # normal desktop run
```

Or use the compiled native launcher:

```bash
g++ -O2 -o launcher/sonance launcher/sonance.cpp \
    $(python3-config --includes) \
    $(python3-config --ldflags --embed)
./launcher/sonance
```

For a user-local installation (same as end users), run:

```bash
./install.sh
```

### Building the native launcher

```bash
g++ -O2 -o launcher/sonance launcher/sonance.cpp \
    $(python3-config --includes) \
    $(python3-config --ldflags --embed)
```

The launcher resolves `main.py` relative to its own location, so it works from
any directory and is safe to package.

---

## Dependencies

Runtime (must be installed on your system):

| Dependency | Purpose | Arch package | Notes |
|------------|---------|--------------|-------|
| Python 3 | Application runtime | `python` | 3.10+ |
| PySide6 | Qt UI toolkit | `python-pyside6` | |
| EasyEffects | DSP service + preset host | `easyeffects` | 8.x |
| LSP plugins | Equalizer, limiter | `lsp-plugins` | LV2 |
| Calf | Bass enhancer | `calf` | LV2 |
| PipeWire | Audio server | `pipewire` | |
| WirePlumber | Session manager | `wireplumber` | Routes streams |
| `pactl` | Sink/volume control | `pipewire-pulse` | |
| `notify-send` | Desktop notifications | `libnotify` | Optional |
| `Inter` font | UI font | — | Falls back to system sans-serif |

Build:

| Dependency | Purpose |
|------------|---------|
| `gcc`/`g++` | Compiling the native launcher |
| `python3-dev` | Python headers for the launcher |
| `make` | Convenience build target |

The `PLUGIN_INSTALL_HINT` shown by Sonance on Arch is:
`sudo pacman -S lsp-plugins calf`

---

## Build instructions

```bash
# 1. Clone
git clone https://github.com/shanthaprasanth/sonance.git
cd sonance

# 2. Build the native launcher (optional; python3 main.py works without it)
make launcher

# 3. Run
./launcher/sonance
# or
python3 main.py
```

There is no Python `setup.py`/`pyproject.toml` install step — Sonance runs
from the cloned directory. If you want a system-wide install, use the Arch
PKGBUILD or wait for the distribution packages.

---

## Troubleshooting

| Problem | Likely cause | Fix |
|---------|--------------|-----|
| `PySide6 is not available` | PySide6 not installed | `sudo pacman -S python-pyside6` (Arch) or your distro's PySide6 package |
| `EasyEffects is not installed` | EasyEffects missing | `sudo pacman -S easyeffects` (Arch); volume/device controls still work |
| `EasyEffects DSP plugins are missing` | `lsp-plugins` / `calf` absent | `sudo pacman -S lsp-plugins calf` (Arch) |
| Enhancement does not start | EasyEffects service not running | Sonance starts it automatically; check `journalctl --user -e \| grep -i easyeffects` |
| No output devices listed | PipeWire not running | `systemctl --user status pipewire pipewire-pulse wireplumber` |
| Theme not following desktop | Qt can't read colour scheme | Pick Dark or Light manually in Settings |
| Settings not saved | Config dir not writable | Check `~/.config/aegis-audio/settings.json` permissions |

Sonance writes settings and presets to
`$XDG_CONFIG_HOME/aegis-audio/settings.json` (usually
`~/.config/aegis-audio/settings.json`). It never touches your system audio
configuration outside EasyEffects' own config.

---

## FAQ

**Q: Is Sonance affiliated with Dolby?**
A: No. It is an independent project. The name "Sonance" is used descriptively
and implies no endorsement or affiliation.

**Q: Does Sonance work with PulseAudio only?**
A: No. Sonance targets PipeWire (via its PulseAudio compatibility layer,
`pactl`). Plain PulseAudio without PipeWire is not supported.

**Q: Does the AppImage include EasyEffects?**
A: No. EasyEffects, PipeWire and WirePlumber are system services installed by
your distribution. The AppImage only bundles Python and Qt.

**Q: Can I use Sonance without EasyEffects?**
A: Partially. Volume, output device, mute, themes and settings work without
EasyEffects, but the equalizer and effects processing require it.

**Q: Where are presets stored?**
A: User presets and settings live in
`$XDG_CONFIG_HOME/aegis-audio/settings.json`. Built-in profiles are shipped
with the application and are never stored there.

**Q: What is the App ID?**
A: `sonance`. It is used for the desktop entry and window identification.

---

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). In short: open an issue to discuss
changes, fork the repository, make your change, and submit a pull request.
Please do not commit personal settings, presets or credentials.

---

## Security policy

See [SECURITY.md](SECURITY.md). Report vulnerabilities privately — do not open
a public issue for security concerns.

---

## Changelog

See [CHANGELOG.md](CHANGELOG.md).

---

## License

See [LICENSE](LICENSE).
