"""Persistent application settings for Sonance.

Settings are stored as JSON under ``$XDG_CONFIG_HOME/aegis-audio/settings.json``
(usually ``~/.config/aegis-audio/settings.json``).  Writes are atomic
(write to a temporary file, then rename) so a crash can never corrupt the
previous configuration.  Loading never raises: a missing or corrupt file
yields defaults.
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from profiles.profiles import BUILTIN_PROFILES, AudioState, default_state

SETTINGS_VERSION = 2
APP_DIR_NAME = "aegis-audio"
THEME_MODES = ("system", "dark", "light")


def default_settings_path() -> Path:
    config_home = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(config_home) / APP_DIR_NAME / "settings.json"


@dataclass
class AppSettings:
    enabled: bool = False
    profile: str = "Music"
    state: AudioState = field(default_factory=default_state)
    custom_state: AudioState | None = None
    volume_percent: int = 70
    device_name: str = ""
    theme: str = "system"
    confirm_destructive: bool = True
    resume_enhancement: bool = True
    notifications: bool = False
    user_presets: dict[str, AudioState] = field(default_factory=dict)

    def sanitized(self) -> "AppSettings":
        profile = self.profile if (
            self.profile in BUILTIN_PROFILES or self.profile == "Custom"
        ) else "Music"
        theme = self.theme if self.theme in THEME_MODES else "system"
        presets: dict[str, AudioState] = {}
        for raw_name, raw_state in list(self.user_presets.items())[:200]:
            name = " ".join(str(raw_name).split()).strip()[:64]
            if not name or name in BUILTIN_PROFILES or name == "Custom":
                continue
            presets[name] = raw_state.sanitized()
        return AppSettings(
            enabled=bool(self.enabled),
            profile=profile,
            state=self.state.sanitized(),
            custom_state=self.custom_state.sanitized() if self.custom_state else None,
            volume_percent=max(0, min(100, int(self.volume_percent))),
            device_name=str(self.device_name or ""),
            theme=theme,
            confirm_destructive=bool(self.confirm_destructive),
            resume_enhancement=bool(self.resume_enhancement),
            notifications=bool(self.notifications),
            user_presets=presets,
        )

    def to_dict(self) -> dict:
        clean = self.sanitized()
        return {
            "version": SETTINGS_VERSION,
            "enabled": clean.enabled,
            "profile": clean.profile,
            "state": clean.state.to_dict(),
            "custom_state": clean.custom_state.to_dict() if clean.custom_state else None,
            "volume_percent": clean.volume_percent,
            "device_name": clean.device_name,
            "theme": clean.theme,
            "confirm_destructive": clean.confirm_destructive,
            "resume_enhancement": clean.resume_enhancement,
            "notifications": clean.notifications,
            "user_presets": {
                name: state.to_dict() for name, state in clean.user_presets.items()
            },
        }

    @classmethod
    def from_dict(cls, data: object) -> "AppSettings":
        if not isinstance(data, dict):
            return cls()
        custom_raw = data.get("custom_state")
        presets_raw = data.get("user_presets")
        user_presets: dict[str, AudioState] = {}
        if isinstance(presets_raw, dict):
            for name, state_raw in presets_raw.items():
                if isinstance(state_raw, dict):
                    user_presets[str(name)] = AudioState.from_dict(state_raw)
        return cls(
            enabled=bool(data.get("enabled", False)),
            profile=str(data.get("profile", "Music")),
            state=AudioState.from_dict(data.get("state")),
            custom_state=AudioState.from_dict(custom_raw) if isinstance(custom_raw, dict) else None,
            volume_percent=int(data.get("volume_percent", 70)) if str(data.get("volume_percent", "")).lstrip("-").isdigit() else 70,
            device_name=str(data.get("device_name", "") or ""),
            theme=str(data.get("theme", "system")),
            confirm_destructive=bool(data.get("confirm_destructive", True)),
            resume_enhancement=bool(data.get("resume_enhancement", True)),
            notifications=bool(data.get("notifications", False)),
            user_presets=user_presets,
        ).sanitized()


class SettingsStore:
    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else default_settings_path()
        self.last_error: str = ""

    def load(self) -> AppSettings:
        try:
            raw = self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return AppSettings()
        except OSError as exc:
            self.last_error = f"Could not read settings ({exc}). Using defaults."
            return AppSettings()
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            self.last_error = f"Settings file is corrupt ({exc}). Using defaults."
            return AppSettings()
        return AppSettings.from_dict(data)

    def save(self, settings: AppSettings) -> bool:
        data = settings.sanitized().to_dict()
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(
                dir=str(self.path.parent), prefix=".settings-", suffix=".tmp"
            )
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    json.dump(data, handle, indent=2)
                    handle.write("\n")
                os.replace(tmp_name, self.path)
            except BaseException:
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass
                raise
            return True
        except OSError as exc:
            self.last_error = f"Could not save settings ({exc})."
            return False
