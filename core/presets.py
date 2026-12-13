"""Safe import/export of Sonance presets.

The documented on-disk format is a small JSON document::

    {
      "format": "sonance-preset",
      "version": 1,
      "name": "My preset",
      "state": {
        "eq": [0.0, ... 10 values ...],
        "bass": 0.0,
        "mid": 0.0,
        "treble": 0.0
      }
    }

Imports never trust the file: every value is type-checked and clamped through
:class:`profiles.profiles.AudioState`.  Unknown keys are ignored so a preset
written by a newer version can still load when its core fields are valid.
"""

from __future__ import annotations

import json
import math
import os
import tempfile
from pathlib import Path

from profiles.profiles import NUM_BANDS, AudioState

PRESET_FORMAT = "sonance-preset"
PRESET_VERSION = 1


class PresetError(ValueError):
    """A user-facing preset validation/IO failure."""


def _number(value: object, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise PresetError(f"{label} must be a number.")
    number = float(value)
    if not math.isfinite(number):
        raise PresetError(f"{label} must be a finite number.")
    return number


def validate_state(raw: object) -> AudioState:
    if not isinstance(raw, dict):
        raise PresetError("Preset state is missing or is not an object.")
    eq_raw = raw.get("eq")
    if not isinstance(eq_raw, list):
        raise PresetError("Preset state must contain an 'eq' list.")
    eq = [_number(value, f"eq[{index}]") for index, value in enumerate(eq_raw)]
    if len(eq) > NUM_BANDS:
        raise PresetError(f"Preset has {len(eq)} EQ bands; at most {NUM_BANDS} are supported.")
    while len(eq) < NUM_BANDS:
        eq.append(0.0)
    return AudioState(
        eq=eq,
        bass=_number(raw.get("bass", 0.0), "bass"),
        mid=_number(raw.get("mid", 0.0), "mid"),
        treble=_number(raw.get("treble", 0.0), "treble"),
    ).sanitized()


def preset_document(name: str, state: AudioState) -> dict:
    clean_name = " ".join(str(name).split()).strip()[:64]
    return {
        "format": PRESET_FORMAT,
        "version": PRESET_VERSION,
        "name": clean_name or "Untitled preset",
        "state": state.sanitized().to_dict(),
    }


def read_preset_file(path: str | Path) -> tuple[str, AudioState]:
    source = Path(path)
    try:
        text = source.read_text(encoding="utf-8")
    except OSError as exc:
        raise PresetError(f"Could not read {source.name}: {exc}") from None
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise PresetError(f"{source.name} is not valid JSON ({exc}).") from None
    if not isinstance(data, dict):
        raise PresetError(f"{source.name} does not contain a preset object.")
    fmt = data.get("format")
    if fmt is not None and fmt != PRESET_FORMAT:
        raise PresetError(
            f"{source.name} uses unsupported preset format '{fmt}'.")
    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        name = source.stem
    state = validate_state(data.get("state", data))
    return " ".join(name.split()).strip()[:64], state


def write_preset_file(path: str | Path, name: str, state: AudioState) -> Path:
    target = Path(path)
    document = preset_document(name, state)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(
            dir=str(target.parent), prefix=".sonance-preset-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(document, handle, indent=2)
                handle.write("\n")
            os.chmod(tmp_name, 0o644)
            os.replace(tmp_name, target)
        except BaseException:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise
    except OSError as exc:
        raise PresetError(f"Could not write {target.name}: {exc}") from None
    return target
