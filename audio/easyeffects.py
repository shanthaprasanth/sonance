"""EasyEffects backend: service management, presets, bypass, device routing.

EasyEffects (8.x) runs as a headless service (``easyeffects --service-mode
--hide-window``), creates the virtual ``easyeffects_sink`` and lets
WirePlumber route application streams through it.  Aegis feeds it a
generated output preset and toggles processing with the official CLI:

* ``easyeffects -l <preset>``  load preset
* ``easyeffects -b 1|2|3``     bypass on / off / query
* ``easyeffects -a output``    last loaded output preset (verification)
* ``easyeffects -q``           quit the service

The DSP plugins themselves are LV2 bundles (LSP for the equalizer and
limiter, Calf for the bass enhancer).  On Arch these come from the
``lsp-plugins`` and ``calf`` packages; :meth:`plugins_available` detects
their absence so the UI can show the exact fix instead of pretending the
equalizer works.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from audio.pipewire import EE_SINK_NAME, PipeWireClient
from audio.runner import BackendError, run_command, run_ok, tool_available
from profiles.profiles import AudioState, build_ee_preset

PRESET_NAME = "aegis-audio"
SERVICE_POLL_TIMEOUT_S = 6.0
SERVICE_POLL_INTERVAL_S = 0.25

PLUGIN_INSTALL_HINT = "sudo pacman -S lsp-plugins calf"


@dataclass
class EasyEffectsStatus:
    installed: bool = False
    plugins_ok: bool = False
    running: bool = False
    bypassed: bool | None = None

    @property
    def ready(self) -> bool:
        return self.installed and self.plugins_ok


def _lv2_roots() -> list[Path]:
    roots: list[Path] = []
    env = os.environ.get("LV2_PATH", "")
    for part in env.split(":"):
        if part:
            roots.append(Path(part))
    roots += [Path("/usr/lib/lv2"), Path("/usr/local/lib/lv2"), Path.home() / ".lv2"]
    seen: list[Path] = []
    for root in roots:
        if root not in seen:
            seen.append(root)
    return seen


def detect_lv2_plugins() -> tuple[bool, bool]:
    """Return (lsp_equalizer_found, calf_found) by scanning LV2 bundles."""
    lsp_found = False
    calf_found = False
    for root in _lv2_roots():
        if not root.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            depth = Path(dirpath).relative_to(root).parts
            if len(depth) > 3:
                dirnames[:] = []
                continue
            lowered = dirpath.lower()
            if "para_equalizer" in lowered:
                lsp_found = True
            if "calf" in lowered:
                calf_found = True
            for name in filenames:
                lowered_name = name.lower()
                if not lowered_name.endswith(".ttl"):
                    continue
                if "para_equalizer" in lowered_name:
                    lsp_found = True
                elif "calf" in lowered_name:
                    calf_found = True
                if lsp_found and calf_found:
                    return True, True
                # A bundle directory named calf.lv2 holds many plugin ttls;
                # one file mentioning BassEnhancer confirms the Calf set.
                if not calf_found and "calf" in lowered:
                    try:
                        text = (Path(dirpath) / name).read_text(
                            encoding="utf-8", errors="ignore")[:65536]
                    except OSError:
                        continue
                    if "BassEnhancer" in text:
                        calf_found = True
            if lsp_found and calf_found:
                return True, True
    return lsp_found, calf_found


def _set_ee_output_device_in_config(sink_name: str) -> bool:
    """Rewrite ``outputDevice`` in EasyEffects' KConfig-style db file.

    Line-based edit so unrelated settings/comments are preserved verbatim.
    Returns True when the file was updated.
    """
    config_home = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    db_file = Path(config_home) / "easyeffects" / "db" / "easyeffectsrc"
    if not db_file.is_file():
        return False
    try:
        lines = db_file.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return False
    out: list[str] = []
    in_section = False
    replaced = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("["):
            in_section = stripped == "[StreamOutputs]"
        if in_section and stripped.startswith("outputDevice=") and not replaced:
            out.append(f"outputDevice={sink_name}")
            replaced = True
            continue
        out.append(line)
    if not replaced:
        return False
    try:
        fd, tmp_name = tempfile.mkstemp(
            dir=str(db_file.parent), prefix=".easyeffectsrc-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write("\n".join(out) + "\n")
            os.replace(tmp_name, db_file)
        except BaseException:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise
        return True
    except OSError:
        return False


class EasyEffectsBackend:
    def __init__(self, pw: PipeWireClient):
        self.pw = pw
        self._proc: subprocess.Popen | None = None
        self._started_by_us = False

    # -- capability probes -------------------------------------------------
    def is_installed(self) -> bool:
        return tool_available("easyeffects")

    def plugins_available(self) -> tuple[bool, bool]:
        return detect_lv2_plugins()

    def service_running(self) -> bool:
        try:
            return self.pw.ee_sink_present()
        except BackendError:
            return False

    def status(self) -> EasyEffectsStatus:
        installed = self.is_installed()
        status = EasyEffectsStatus(installed=installed)
        if not installed:
            return status
        lsp_ok, calf_ok = self.plugins_available()
        status.plugins_ok = lsp_ok and calf_ok
        status.running = self.service_running()
        if status.running:
            try:
                status.bypassed = self.get_bypass()
            except BackendError:
                status.bypassed = None
        return status

    # -- service lifecycle ---------------------------------------------------
    def ensure_service(self) -> None:
        if not self.is_installed():
            raise BackendError(
                "EasyEffects is not installed. Install it with: "
                "sudo pacman -S easyeffects")
        if self.service_running():
            return
        ee = shutil.which("easyeffects") or "easyeffects"
        try:
            self._proc = subprocess.Popen(
                [ee, "--service-mode", "--hide-window"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        except OSError as exc:
            raise BackendError(f"Could not start EasyEffects service: {exc}") from None
        self._started_by_us = True
        deadline = time.monotonic() + SERVICE_POLL_TIMEOUT_S
        while time.monotonic() < deadline:
            if self.service_running():
                return
            if self._proc.poll() is not None:
                break
            time.sleep(SERVICE_POLL_INTERVAL_S)
        raise BackendError(
            "EasyEffects service did not come up. Check PipeWire/WirePlumber "
            "and run 'journalctl --user -e' for details.")

    def quit_service(self) -> None:
        if not self.service_running():
            return
        try:
            run_command(["easyeffects", "-q"], timeout=5.0)
        except BackendError:
            pass
        deadline = time.monotonic() + 4.0
        while time.monotonic() < deadline:
            if not self.service_running():
                break
            time.sleep(0.2)
        if self._proc is not None and self._proc.poll() is None:
            self._proc.terminate()

    # -- bypass / preset CLI ---------------------------------------------------
    def set_bypass(self, bypassed: bool) -> None:
        run_ok(
            ["easyeffects", "-b", "1" if bypassed else "2"],
            timeout=8.0, context="Toggling EasyEffects bypass",
        )

    def get_bypass(self) -> bool:
        out = run_ok(["easyeffects", "-b", "3"], timeout=8.0, context="Reading bypass state")
        value = out.strip().splitlines()[0].strip() if out.strip() else ""
        if value == "1":
            return True
        if value == "2":
            return False
        raise BackendError("Could not read EasyEffects bypass state.")

    def last_loaded_output_preset(self) -> str:
        out = run_command(["easyeffects", "-a", "output"], timeout=8.0)
        return out.stdout.strip().splitlines()[0].strip() if out.stdout.strip() else ""

    def preset_file_path(self) -> Path:
        data_home = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
        return Path(data_home) / "easyeffects" / "output" / f"{PRESET_NAME}.json"

    def write_preset(self, state: AudioState) -> Path:
        path = self.preset_file_path()
        preset = build_ee_preset(state)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(
                dir=str(path.parent), prefix=".aegis-audio-", suffix=".tmp")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    json.dump(preset, handle, indent=2)
                    handle.write("\n")
                os.replace(tmp_name, path)
            except BaseException:
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass
                raise
        except OSError as exc:
            raise BackendError(f"Could not write EasyEffects preset: {exc}") from None
        return path

    def load_preset(self) -> None:
        run_ok(
            ["easyeffects", "-l", PRESET_NAME],
            timeout=10.0, context=f"Loading preset '{PRESET_NAME}'",
        )

    def apply_state(self, state: AudioState) -> None:
        """Write + load the generated preset and enable processing.

        Raises BackendError if EasyEffects is missing, its LV2 plugins are
        absent, or the preset cannot be verified as loaded — the UI must
        never claim enhancement is on in those cases.
        """
        if not self.is_installed():
            raise BackendError(
                "EasyEffects is not installed. Install it with: "
                "sudo pacman -S easyeffects")
        lsp_ok, calf_ok = self.plugins_available()
        if not (lsp_ok and calf_ok):
            missing = []
            if not lsp_ok:
                missing.append("lsp-plugins")
            if not calf_ok:
                missing.append("calf")
            raise BackendError(
                "EasyEffects DSP plugins are missing ("
                + ", ".join(missing)
                + f"). Install them with: {PLUGIN_INSTALL_HINT}")
        self.write_preset(state)
        self.ensure_service()
        self.load_preset()
        self.set_bypass(False)
        if self.last_loaded_output_preset() != PRESET_NAME:
            # EasyEffects caches its preset list at startup; a preset file
            # created while an older service instance was already running
            # can need one service restart.  Retry exactly once.
            self.quit_service()
            self.ensure_service()
            self.load_preset()
            self.set_bypass(False)
            if self.last_loaded_output_preset() != PRESET_NAME:
                raise BackendError(
                    "EasyEffects did not accept the Sonance preset. "
                    "Run 'journalctl --user -e | grep -i easyeffects' for details.")

    def set_output_device(self, sink_name: str) -> None:
        """Route processed audio to ``sink_name``.

        EasyEffects remembers its output device in its own config
        (``[StreamOutputs] outputDevice``) and overwrites that file when it
        saves settings on exit, so the reliable sequence is: update the
        system default sink, quit the service, edit the config, relaunch.
        The caller re-applies the preset/bypass state afterwards.
        """
        self.pw.set_default_sink(sink_name)
        was_running = self.service_running()
        if was_running:
            self.quit_service()
        edited = _set_ee_output_device_in_config(sink_name)
        if not was_running and not edited:
            # Fresh system with no EE config yet: EE will adopt the current
            # default sink on first start.  Nothing more to do.
            return
        if was_running:
            self.ensure_service()
