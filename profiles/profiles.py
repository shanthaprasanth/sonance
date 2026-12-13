"""Audio profiles and EasyEffects preset generation for Sonance.

This module is pure logic: it knows nothing about PipeWire, EasyEffects
processes, or Qt.  It defines the 10-band EQ model, the built-in profiles,
tone-control mapping, anti-clipping preamp calculation, and translation of
an :class:`AudioState` into an EasyEffects output preset document.

EasyEffects preset format (verified against EasyEffects 8.3.3):
preset files live in ``$XDG_DATA_HOME/easyeffects/output/<name>.json`` and
are loaded with ``easyeffects -l <name>``.  The equalizer plugin instance is
``equalizer#0`` with ``left``/``right`` channel band dictionaries keyed
``band0`` .. ``band9``.
"""

from __future__ import annotations

from dataclasses import dataclass, field

BAND_FREQS_HZ: list[int] = [31, 62, 125, 250, 500, 1000, 2000, 4000, 8000, 16000]
BAND_LABELS: list[str] = [
    "31 Hz", "62 Hz", "125 Hz", "250 Hz", "500 Hz",
    "1 kHz", "2 kHz", "4 kHz", "8 kHz", "16 kHz",
]
NUM_BANDS = len(BAND_FREQS_HZ)
GAIN_MIN = -12.0
GAIN_MAX = 12.0
TONE_MIN = -12.0
TONE_MAX = 12.0

# Per-band Q values for the parametric bells.  Low/high extremes use a
# slightly wider Q so the shelf-like ends of the spectrum feel natural.
BAND_Q: list[float] = [1.0, 1.2, 1.41, 1.41, 1.41, 1.41, 1.41, 1.41, 1.2, 1.0]

# How each tone control (Bass / Mid / Treble, each -12..+12 dB) contributes
# to the 10 EQ bands.  This is what makes the three big tone sliders feel
# like classic amplifier tone controls on top of the graphic EQ.
TONE_BAND_WEIGHTS: dict[str, dict[int, float]] = {
    "bass": {0: 1.0, 1: 0.85, 2: 0.4},
    "mid": {3: 0.4, 4: 0.65, 5: 1.0, 6: 0.65},
    "treble": {7: 0.4, 8: 0.85, 9: 1.0},
}

# Anti-clipping: for every dB of maximum positive gain we pre-attenuate.
PREAMP_RATIO = 0.6
PREAMP_MAX_ATTENUATION_DB = 6.0

LIMITER_THRESHOLD_DB = -1.0


def clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(value)))


def clamp_gain(value: float) -> float:
    return clamp(value, GAIN_MIN, GAIN_MAX)


def tone_to_bass_enhancer_amount(bass_tone_db: float) -> float:
    """Map the Bass tone slider (dB) to the Calf bass-enhancer amount 0..10.

    Positive bass adds harmonic enhancement; zero or negative bass disables
    the enhancer completely (it is bypassed in the generated preset).
    """
    return round(clamp(bass_tone_db, 0.0, 12.0) / 12.0 * 10.0, 1)


@dataclass
class AudioState:
    """One complete, applicable audio configuration."""

    eq: list[float] = field(default_factory=lambda: [0.0] * NUM_BANDS)
    bass: float = 0.0
    mid: float = 0.0
    treble: float = 0.0

    def sanitized(self) -> "AudioState":
        """Return a copy with every value validated and clamped."""
        eq = [clamp_gain(v) for v in list(self.eq)[:NUM_BANDS]]
        while len(eq) < NUM_BANDS:
            eq.append(0.0)
        return AudioState(
            eq=eq,
            bass=clamp(self.bass, TONE_MIN, TONE_MAX),
            mid=clamp(self.mid, TONE_MIN, TONE_MAX),
            treble=clamp(self.treble, TONE_MIN, TONE_MAX),
        )

    def tone_offsets(self) -> list[float]:
        offsets = [0.0] * NUM_BANDS
        for tone_name, tone_value in (
            ("bass", self.bass),
            ("mid", self.mid),
            ("treble", self.treble),
        ):
            for band, weight in TONE_BAND_WEIGHTS[tone_name].items():
                offsets[band] += tone_value * weight
        return offsets

    def effective_eq(self) -> list[float]:
        """Base EQ plus tone offsets, clamped to the slider range."""
        state = self.sanitized()
        offsets = state.tone_offsets()
        return [clamp_gain(base + off) for base, off in zip(state.eq, offsets)]

    def preamp_db(self) -> float:
        """Negative gain applied before the chain to prevent clipping."""
        peak = max([0.0] + self.effective_eq())
        return -min(PREAMP_MAX_ATTENUATION_DB, peak * PREAMP_RATIO)

    def bass_enhancer_amount(self) -> float:
        return tone_to_bass_enhancer_amount(self.sanitized().bass)

    def to_dict(self) -> dict:
        state = self.sanitized()
        return {
            "eq": state.eq,
            "bass": state.bass,
            "mid": state.mid,
            "treble": state.treble,
        }

    @classmethod
    def from_dict(cls, data: object) -> "AudioState":
        if not isinstance(data, dict):
            return cls()
        try:
            state = cls(
                eq=[float(v) for v in data.get("eq", [])],
                bass=float(data.get("bass", 0.0)),
                mid=float(data.get("mid", 0.0)),
                treble=float(data.get("treble", 0.0)),
            )
        except (TypeError, ValueError):
            return cls()
        return state.sanitized()


@dataclass(frozen=True)
class Profile:
    name: str
    description: str
    state: AudioState


def _profile(name: str, description: str, eq: list[float],
             bass: float = 0.0, mid: float = 0.0, treble: float = 0.0) -> Profile:
    return Profile(name=name, description=description,
                   state=AudioState(eq=list(eq), bass=bass, mid=mid, treble=treble))


BUILTIN_PROFILES: dict[str, Profile] = {
    "Music": _profile(
        "Music", "Warm lows, gentle presence and airy highs for everyday listening.",
        [3.0, 2.5, 1.5, 0.5, -0.5, 0.0, 0.5, 1.5, 2.5, 2.0],
        bass=3.0, mid=0.0, treble=1.0,
    ),
    "Movie": _profile(
        "Movie", "Deep bass and clear dialogue for film and video playback.",
        [5.0, 4.0, 2.0, 1.0, 0.0, -0.5, -1.0, 0.0, 1.0, 1.5],
        bass=6.0, mid=-1.0, treble=0.0,
    ),
    "Gaming": _profile(
        "Gaming", "Boosted mids and highs for footsteps, cues and positional clarity.",
        [1.5, 2.5, 1.5, 0.5, 1.0, 2.0, 3.0, 2.5, 1.0, 0.0],
        bass=2.0, mid=2.0, treble=1.0,
    ),
    "Voice": _profile(
        "Voice", "Cuts boom and rumble, emphasises speech intelligibility.",
        [-3.0, -2.0, -0.5, 1.0, 3.0, 4.0, 3.0, 1.0, -1.0, -3.0],
        bass=-4.0, mid=3.0, treble=-1.0,
    ),
}

PROFILE_NAMES: list[str] = [*BUILTIN_PROFILES.keys(), "Custom"]

EQ_PRESETS: dict[str, list[float]] = {
    "Flat": [0.0] * NUM_BANDS,
    "Bass Boost": [6.0, 5.0, 3.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
    "Vocal": [-3.0, -2.0, 0.0, 2.0, 4.0, 5.0, 4.0, 2.0, 0.0, -2.0],
    "Treble Boost": [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 2.0, 4.0, 6.0],
}


def default_state() -> AudioState:
    return BUILTIN_PROFILES["Music"].state.sanitized()


def _eq_channel(gains: list[float]) -> dict:
    return {
        f"band{i}": {
            "frequency": float(BAND_FREQS_HZ[i]),
            "gain": clamp_gain(gains[i]),
            "mode": "RLC (BT)",
            "mute": False,
            "q": BAND_Q[i],
            "slope": "x1",
            "solo": False,
            "type": "Bell",
            "width": 4.0,
        }
        for i in range(NUM_BANDS)
    }


def build_ee_preset(state: AudioState) -> dict:
    """Translate an :class:`AudioState` into an EasyEffects output preset.

    Chain: 10-band equalizer -> bass enhancer (when Bass tone > 0) ->
    limiter at -1 dB.  The equalizer output gain carries the anti-clipping
    preamp so boosted profiles cannot slam the output stage.
    """
    clean = state.sanitized()
    gains = clean.effective_eq()
    enhancer_amount = clean.bass_enhancer_amount()

    plugins_order = ["equalizer#0"]
    output: dict = {
        "blocklist": [],
        "plugins_order": plugins_order,
        "equalizer#0": {
            "balance": 0.0,
            "bypass": False,
            "decramp": "Off",
            "input-gain": 0.0,
            "mode": "IIR",
            "num-bands": NUM_BANDS,
            "output-gain": round(clean.preamp_db(), 2),
            "pitch-left": 0.0,
            "pitch-right": 0.0,
            "split-channels": False,
            "left": _eq_channel(gains),
            "right": _eq_channel(gains),
        },
    }

    if enhancer_amount > 0.0:
        plugins_order.append("bass_enhancer#0")
        output["bass_enhancer#0"] = {
            "amount": enhancer_amount,
            "blend": -5.0,
            "bypass": False,
            "floor": 10.0,
            "floor-active": True,
            "harmonics": 8.5,
            "input-gain": 0.0,
            "output-gain": 0.0,
            "scope": 150.0,
        }

    plugins_order.append("limiter#0")
    output["limiter#0"] = {
        "bypass": False,
        "input-gain": 0.0,
        "output-gain": 0.0,
        "threshold": LIMITER_THRESHOLD_DB,
    }

    return {"output": output}
