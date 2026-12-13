# Changelog

## [0.3.0] — Unreleased

### Added
- Native C++ launcher (`launcher/sonance`), relocatable (no hardcoded path)
- 10-band parametric equalizer (31 Hz–16 kHz, ±12 dB) with anti-clipping preamp
- Tone controls: Bass, Midrange, Treble
- Built-in profiles: Music, Movie, Gaming, Voice (read-only, restorable)
- User presets: save, rename, duplicate, delete, export, import (JSON)
- Effects page showing only available processing (EQ, bass enhancer, limiter)
- Dark, Light and Follow-system themes, applied live
- Output device selection via `pactl`, master volume capped at 100 %, mute
- PipeWire + EasyEffects integration; EasyEffects service lifecycle management
- Desktop notifications via `notify-send` (optional)
- Freedesktop autostart entry ("Launch Sonance at login")
- Keyboard shortcuts (Ctrl+1…6, Ctrl+E, Ctrl+M, Ctrl+R, Ctrl+S, Ctrl+T, Ctrl+Q)
- App ID `sonance`; Wayland-aware theme following
- Application icon (`assets/sonance.svg`) and desktop file
- Packaging: Flatpak manifest, Arch PKGBUILD, AppImage build plan
- GitHub Actions build/test/release workflows
- README, CONTRIBUTING, SECURITY, CHANGELOG, LICENSE

### Notes
- Processing requires EasyEffects plus `lsp-plugins` and `calf` LV2 plugins.
- Volume and device controls work without EasyEffects.
- Compressor, stereo widening, noise reduction, noise gate, reverb and voice
  enhancement are not implemented and are not exposed.
