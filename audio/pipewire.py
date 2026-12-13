"""PipeWire / PulseAudio device and volume access via pactl.

Aegis uses PipeWire's PulseAudio compatibility layer (``pactl`` ships with
PipeWire on CachyOS/Arch) for sink enumeration, default-sink selection and
volume/mute control of the *real* hardware outputs.  EasyEffects' virtual
sink (``easyeffects_sink``) is filtered out of the user-visible device list;
its volume follows the hardware sink it feeds.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from audio.runner import BackendError, run_command, run_ok, tool_available

EE_SINK_NAME = "easyeffects_sink"
EE_SOURCE_NAME = "easyeffects_source"


@dataclass
class SinkInfo:
    name: str
    description: str
    index: int = -1
    is_default: bool = False
    volume_percent: int = 100
    muted: bool = False
    state: str = ""

    @property
    def short_label(self) -> str:
        return short_sink_label(self.description or self.name)


def short_sink_label(description: str) -> str:
    """Trim verbose PipeWire descriptions down to a friendly, distinct label."""
    text = " ".join(description.split()).strip()
    if not text:
        return description
    lowered = text.lower()
    # Most desktop descriptions look like
    # "500 Series Chipset ... (HD Audio) HDMI / DisplayPort 1 Output ...".
    # Keep only the part after the codec marker so the port stays visible.
    for marker in ("(hd audio) ", "hd audio "):
        pos = lowered.rfind(marker)
        if pos >= 0:
            text = text[pos + len(marker):].strip()
            lowered = text.lower()
            break
    else:
        marker = "built-in audio "
        pos = lowered.rfind(marker)
        if pos > 0:
            text = text[pos + len(marker):].strip()
            lowered = text.lower()
    text = text.replace("HDMI / DisplayPort", "HDMI/DP").strip()
    if text.lower().startswith("controller "):
        text = text[len("controller "):].strip()
    # A bare "(Stereo)" adds no information once a port is named.
    if text.lower().endswith(" (stereo)") and len(text) > 24:
        text = text[: -len(" (Stereo)")].strip()
    return text.strip(" -–—") or description.strip()


def _parse_sinks(text: str) -> list[SinkInfo]:
    sinks: list[SinkInfo] = []
    blocks = re.split(r"(?m)^Sink #", text)
    for block in blocks[1:]:
        fields: dict[str, str] = {}
        volume_percent = 100
        muted = False
        for line in block.splitlines():
            stripped = line.strip()
            if stripped.startswith("Name:"):
                fields["name"] = stripped[5:].strip()
            elif stripped.startswith("Description:"):
                fields["description"] = stripped[12:].strip()
            elif stripped.startswith("State:"):
                fields["state"] = stripped[6:].strip()
            elif stripped.startswith("Mute:"):
                muted = stripped[5:].strip().lower() == "yes"
            elif stripped.startswith("Volume:"):
                match = re.search(r"(\d+)%", stripped)
                if match:
                    volume_percent = int(match.group(1))
        name = fields.get("name", "")
        if not name:
            continue
        head = block.splitlines()[0] if block.splitlines() else ""
        try:
            index = int(head.split()[0])
        except (ValueError, IndexError):
            index = -1
        sinks.append(SinkInfo(
            name=name,
            description=fields.get("description", name),
            index=index,
            volume_percent=volume_percent,
            muted=muted,
            state=fields.get("state", ""),
        ))
    return sinks


class PipeWireClient:
    """Thin, safe wrapper around pactl/wpctl.  Raises BackendError."""

    def available(self) -> bool:
        return tool_available("pactl")

    def server_info(self) -> dict[str, str]:
        proc = run_command(["pactl", "info"], timeout=8.0)
        if proc.returncode != 0:
            raise BackendError("PipeWire/PulseAudio server is not reachable.")
        info: dict[str, str] = {}
        for line in proc.stdout.splitlines():
            if ": " in line:
                key, value = line.split(": ", 1)
                info[key.strip()] = value.strip()
        return info

    def list_sinks(self, include_ee: bool = False) -> list[SinkInfo]:
        try:
            info = self.server_info()
        except BackendError:
            info = {}
        default_name = info.get("Default Sink", "")
        text = run_ok(["pactl", "list", "sinks"], timeout=10.0, context="Listing audio outputs")
        sinks = _parse_sinks(text)
        for sink in sinks:
            sink.is_default = sink.name == default_name
        if include_ee:
            return sinks
        return [s for s in sinks if s.name not in (EE_SINK_NAME, EE_SOURCE_NAME)]

    def ee_sink_present(self) -> bool:
        sinks = self.list_sinks(include_ee=True)
        return any(s.name == EE_SINK_NAME for s in sinks)

    def get_volume_percent(self, sink_name: str) -> int:
        out = run_ok(
            ["pactl", "get-sink-volume", sink_name],
            timeout=8.0, context="Reading volume",
        )
        # "Volume: front-left: 42598 /  65% / -11.17 dB, ..."
        match = re.search(r"(\d+)%", out)
        if not match:
            raise BackendError(f"Could not parse volume for {sink_name}.")
        return int(match.group(1))

    def get_muted(self, sink_name: str) -> bool:
        out = run_ok(
            ["pactl", "get-sink-mute", sink_name],
            timeout=8.0, context="Reading mute state",
        )
        return "mute: yes" in out.lower()

    def set_volume_percent(self, sink_name: str, percent: int) -> None:
        # Hard cap at 100%: Aegis never amplifies the hardware sink beyond
        # unity, preventing accidental clipping/over-driving.
        clamped = max(0, min(100, int(percent)))
        run_ok(
            ["pactl", "set-sink-volume", sink_name, f"{clamped}%"],
            timeout=8.0, context="Setting volume",
        )

    def set_muted(self, sink_name: str, muted: bool) -> None:
        run_ok(
            ["pactl", "set-sink-mute", sink_name, "1" if muted else "0"],
            timeout=8.0, context="Setting mute",
        )

    def set_default_sink(self, sink_name: str) -> None:
        run_ok(
            ["pactl", "set-default-sink", sink_name],
            timeout=8.0, context="Selecting output device",
        )

    def default_sink_name(self) -> str:
        return self.server_info().get("Default Sink", "")
