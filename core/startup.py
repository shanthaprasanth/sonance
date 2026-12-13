"""XDG autostart integration for Sonance.

The Startup setting is backed by a real freedesktop autostart entry under
``$XDG_CONFIG_HOME/autostart/sonance.desktop``.  Nothing is stored in
Sonance's own settings file, so the desktop entry remains the single source
of truth and can also be removed by the user with any desktop tool.
"""

from __future__ import annotations

import os
import shlex
import tempfile
from pathlib import Path

AUTOSTART_NAME = "sonance.desktop"


class StartupError(RuntimeError):
    """A user-facing autostart read/write failure."""


def autostart_path() -> Path:
    config_home = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(config_home) / "autostart" / AUTOSTART_NAME


def _launch_command() -> str:
    project_root = Path(__file__).resolve().parent.parent
    launcher = project_root / "launcher" / "sonance"
    if launcher.is_file():
        return shlex.quote(str(launcher))
    return f"{shlex.quote(str(project_root / 'main.py'))}"


def is_enabled() -> bool:
    try:
        return autostart_path().is_file()
    except OSError:
        return False


def _desktop_entry() -> str:
    command = _launch_command()
    project_root = Path(__file__).resolve().parent.parent
    icon = project_root / "assets" / "sonance.svg"
    icon_value = str(icon) if icon.is_file() else "sonance"
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=Sonance\n"
        "GenericName=Audio Enhancement\n"
        "Comment=Independent PipeWire audio enhancement\n"
        f"Exec={command}\n"
        f"Icon={icon_value}\n"
        "Terminal=false\n"
        "Categories=AudioVideo;Audio;\n"
        "StartupNotify=false\n"
        "X-GNOME-Autostart-enabled=true\n"
    )


def set_enabled(enabled: bool) -> None:
    """Create or remove the autostart entry atomically."""
    path = autostart_path()
    if not enabled:
        try:
            path.unlink()
        except FileNotFoundError:
            return
        except OSError as exc:
            raise StartupError(f"Could not remove {path.name}: {exc}") from None
        return

    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(
            dir=str(path.parent), prefix=".sonance-autostart-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(_desktop_entry())
            os.chmod(tmp_name, 0o644)
            os.replace(tmp_name, path)
        except BaseException:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise
    except OSError as exc:
        raise StartupError(f"Could not write {path.name}: {exc}") from None
