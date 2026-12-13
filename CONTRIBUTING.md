# Contributing to Sonance

Thank you for wanting to contribute to Sonance. This guide explains how to
propose changes, report bugs and submit improvements.

## How to contribute

1. **Discuss first.** Open an issue to describe the problem or feature before
   writing code. This avoids duplicated effort and keeps the project focused.
2. **Fork the repository.** Create a personal fork of Sonance.
3. **Create a branch.** Name it something descriptive, e.g.
   `fix/volume-mute-race` or `feature/flatpak-build`.
4. **Make your change.** Follow the existing code style and keep changes
   small and focused.
5. **Test.** Run the application and any existing tests on your system.
6. **Submit a pull request.** Describe what changed, why, and how to test it.

## What not to commit

Never commit:

- Personal settings or presets (`$XDG_CONFIG_HOME/aegis-audio/settings.json`)
- Build caches and compiled artifacts (`__pycache__/`, `*.pyc`, `launcher/sonance`)
- Private credentials, tokens or keys
- Local environment files (`.env`)
- Temporary test files

The `.gitignore` covers most of these; please respect it anyway.

## Code style

- Match the surrounding file's style (indentation, naming, docstrings).
- Python: type annotations where the file already uses them, docstrings on
  public modules and classes.
- C++: keep the launcher small and dependency-free apart from Python's C API.
- Do not add comments explaining obvious code; explain *why* something is done
  when it is not obvious.

## Audio behaviour

Sonance never amplifies hardware output above 100 %, never overwrites user
presets silently, and treats EasyEffects plugins as optional — volume and
device controls keep working without them. Any change to audio behaviour must
preserve those guarantees.

## License

By contributing, you agree your contributions are licensed under the same
license as the project (see LICENSE).
