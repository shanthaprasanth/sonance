"""Central design tokens and theme management for Sonance.

Every colour used by the application lives here.  Components either read the
active token set directly (custom QPainter surfaces) or are styled from the
generated stylesheet.  Keeping the palette in one place is what makes live
switching between dark, light and follow-system mode reliable.

The look is "liquid glass" built from layered translucency: gradients, fine
silver edge highlights and soft inner/outer shadows.  It is deliberately *not*
a real backdrop blur; no platform blur is claimed or simulated as such.
"""

from __future__ import annotations

from dataclasses import dataclass
from string import Template

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QApplication

THEME_MODES = ("system", "dark", "light")
THEME_LABELS = {"system": "Follow system", "dark": "Dark", "light": "Light"}


@dataclass(frozen=True)
class ThemeTokens:
    """One complete palette.  All values are CSS hex strings."""

    name: str
    is_dark: bool

    # Window / chrome
    window_top: str
    window_mid: str
    window_bottom: str
    sidebar_bg: str
    sidebar_border: str

    # Typography
    text: str
    text_strong: str
    text_secondary: str
    text_muted: str
    text_faint: str
    accent: str
    accent_text: str

    # Surfaces
    panel_top: str
    panel_bottom: str
    panel_prominent_top: str
    panel_prominent_bottom: str
    panel_border: str

    band_top: str
    band_bottom: str
    band_hover_top: str
    band_hover_bottom: str
    band_border: str

    card_top: str
    card_bottom: str
    card_hover_top: str
    card_hover_bottom: str
    card_selected_top: str
    card_selected_bottom: str
    card_selected_hover_top: str
    card_selected_hover_bottom: str
    card_border: str
    card_border_selected: str
    card_text: str
    card_text_selected: str
    card_desc: str
    card_desc_selected: str

    # Controls
    button_bg: str
    button_border: str
    button_hover: str
    button_hover_border: str
    button_pressed: str
    button_text: str
    input_bg: str
    input_border: str
    input_hover_border: str
    selection_bg: str
    selection_text: str
    nav_hover: str
    nav_checked: str
    nav_text: str
    nav_text_checked: str

    # Sliders
    track_dark: str
    track_mid: str
    track_light: str
    fill_top: str
    fill_bottom: str
    handle_top: str
    handle_bottom: str
    handle_edge: str
    zero_line: str

    # Toggle
    toggle_off_track: str
    toggle_on_track: str
    toggle_off_knob: str
    toggle_on_knob: str
    toggle_border: str

    # Semantic
    success: str
    warning: str
    error: str
    error_bg: str
    error_border: str

    # Painting intensity
    shadow_strength: float
    highlight_strength: float


DARK = ThemeTokens(
    name="dark",
    is_dark=True,
    window_top="#141416",
    window_mid="#0c0c0d",
    window_bottom="#070708",
    sidebar_bg="#0b0b0d",
    sidebar_border="#1f1f23",
    text="#f2f2f2",
    text_strong="#ffffff",
    text_secondary="#a7a7ab",
    text_muted="#8b8b90",
    text_faint="#7d7d84",
    accent="#e8e8ee",
    accent_text="#0d0d0f",
    panel_top="#1b1b1e",
    panel_bottom="#111113",
    panel_prominent_top="#232327",
    panel_prominent_bottom="#18181b",
    panel_border="#28282c",
    band_top="#1f1f23",
    band_bottom="#141416",
    band_hover_top="#26262b",
    band_hover_bottom="#19191c",
    band_border="#2c2c31",
    card_top="#1d1d20",
    card_bottom="#141416",
    card_hover_top="#25252a",
    card_hover_bottom="#1a1a1d",
    card_selected_top="#303036",
    card_selected_bottom="#222226",
    card_selected_hover_top="#37373d",
    card_selected_hover_bottom="#28282d",
    card_border="#2b2b30",
    card_border_selected="#6c6c78",
    card_text="#ededf0",
    card_text_selected="#fbfbfc",
    card_desc="#8f8f94",
    card_desc_selected="#c2c2c8",
    button_bg="#1c1c1d",
    button_border="#2e2e2f",
    button_hover="#282829",
    button_hover_border="#3d3d3f",
    button_pressed="#101011",
    button_text="#f2f2f2",
    input_bg="#1c1c1d",
    input_border="#2e2e2f",
    input_hover_border="#3d3d3f",
    selection_bg="#e8e8ee",
    selection_text="#0d0d0f",
    nav_hover="#1a1a1d",
    nav_checked="#212126",
    nav_text="#8f8f93",
    nav_text_checked="#f2f2f2",
    track_dark="#151517",
    track_mid="#26262a",
    track_light="#19191c",
    fill_top="#c4c4cc",
    fill_bottom="#7e7e87",
    handle_top="#fbfbfc",
    handle_bottom="#b8b8be",
    handle_edge="#101012",
    zero_line="#e2e2e8",
    toggle_off_track="#2b2b2d",
    toggle_on_track="#f2f2f2",
    toggle_off_knob="#8a8a8e",
    toggle_on_knob="#101011",
    toggle_border="#3a3a3c",
    success="#d6d6d8",
    warning="#d9a441",
    error="#e08a84",
    error_bg="#2a1717",
    error_border="#6e2b28",
    shadow_strength=1.0,
    highlight_strength=1.0,
)

LIGHT = ThemeTokens(
    name="light",
    is_dark=False,
    window_top="#f8f8fa",
    window_mid="#eeeef1",
    window_bottom="#e4e4e8",
    sidebar_bg="#f1f1f4",
    sidebar_border="#dcdde2",
    text="#1d1d20",
    text_strong="#0c0c0e",
    text_secondary="#4c4c52",
    text_muted="#626269",
    text_faint="#73737b",
    accent="#2f3136",
    accent_text="#f8f8fa",
    panel_top="#ffffff",
    panel_bottom="#f2f2f5",
    panel_prominent_top="#ffffff",
    panel_prominent_bottom="#ececf0",
    panel_border="#dfe0e5",
    band_top="#fbfbfd",
    band_bottom="#f0f0f4",
    band_hover_top="#ffffff",
    band_hover_bottom="#f6f6f9",
    band_border="#e1e2e7",
    card_top="#f9f9fb",
    card_bottom="#efeff3",
    card_hover_top="#ffffff",
    card_hover_bottom="#f6f6f9",
    card_selected_top="#3a3d44",
    card_selected_bottom="#2a2c32",
    card_selected_hover_top="#44474f",
    card_selected_hover_bottom="#33353c",
    card_border="#d7d8de",
    card_border_selected="#9a9ca6",
    card_text="#2a2a2f",
    card_text_selected="#fbfbfc",
    card_desc="#6b6b72",
    card_desc_selected="#cfd0d6",
    button_bg="#ffffff",
    button_border="#d5d7dd",
    button_hover="#f7f7fa",
    button_hover_border="#bfc1c9",
    button_pressed="#e8e9ee",
    button_text="#24242a",
    input_bg="#ffffff",
    input_border="#d5d7dd",
    input_hover_border="#bfc1c9",
    selection_bg="#3a3d44",
    selection_text="#ffffff",
    nav_hover="#e7e8ec",
    nav_checked="#ffffff",
    nav_text="#5c5c64",
    nav_text_checked="#1d1d20",
    track_dark="#c9cbd2",
    track_mid="#dedfe4",
    track_light="#d2d4da",
    fill_top="#4b4e56",
    fill_bottom="#2f3137",
    handle_top="#ffffff",
    handle_bottom="#c9cbd2",
    handle_edge="#9a9ca3",
    zero_line="#3f424a",
    toggle_off_track="#d3d5da",
    toggle_on_track="#2c2e33",
    toggle_off_knob="#ffffff",
    toggle_on_knob="#f7f7f9",
    toggle_border="#b9bbc2",
    success="#3d6b4f",
    warning="#946511",
    error="#a13f37",
    error_bg="#fdecea",
    error_border="#e2b6b1",
    shadow_strength=0.42,
    highlight_strength=0.55,
)

_TOKENS = {"dark": DARK, "light": LIGHT}
_current: ThemeTokens = DARK


def current_tokens() -> ThemeTokens:
    return _current


def tokens_for(name: str) -> ThemeTokens:
    return _TOKENS.get(name, DARK)


def set_current_tokens(tokens: ThemeTokens) -> None:
    global _current
    _current = tokens


# ---------------------------------------------------------------------------
# stylesheet
# ---------------------------------------------------------------------------
_QSS = Template(
    """
* {
    font-family: "Inter", "Cantarell", "Noto Sans", "DejaVu Sans", sans-serif;
    font-size: 13px;
    color: ${text};
    outline: none;
}
QMainWindow, QWidget#centralRoot {
    background-color: qradialgradient(cx:0.5, cy:0.22, radius:0.95,
        fx:0.5, fy:0.22, stop:0 ${window_top},
        stop:0.62 ${window_mid}, stop:1 ${window_bottom});
}
QWidget#page, QWidget#scrollContent { background: transparent; }
QLabel { background: transparent; }
QLabel#windowTitle { font-size: 21px; font-weight: 700; letter-spacing: 2px; }
QLabel#navBrand { font-size: 17px; font-weight: 700; letter-spacing: 2.4px; }
QLabel#navSubtitle { color: ${text_muted}; font-size: 10px; letter-spacing: 0.4px; }
QLabel#navSection {
    color: ${text_muted}; font-size: 9px; font-weight: 700; letter-spacing: 1.8px;
}
QLabel#versionPill {
    font-size: 11px; font-weight: 600; color: ${accent_text};
    background-color: ${accent}; border-radius: 9px; padding: 3px 10px;
}
QLabel#pageTitle { font-size: 26px; font-weight: 700; }
QLabel#pageSubtitle { color: ${text_secondary}; font-size: 13px; }
QLabel#heroTitle { font-size: 32px; font-weight: 700; }
QLabel#subtitle { color: ${text_secondary}; font-size: 13px; }
QLabel#sectionTitle {
    font-size: 11px; font-weight: 700; letter-spacing: 2px; color: ${text_secondary};
}
QLabel#panelTitle {
    font-size: 11px; font-weight: 700; letter-spacing: 1.6px; color: ${text_secondary};
}
QLabel#cardTitle { font-size: 20px; font-weight: 700; }
QLabel#controlTitle { font-size: 14px; font-weight: 600; }
QLabel#valueLabel { font-size: 13px; font-weight: 600; color: ${text_strong}; }
QLabel#muted { color: ${text_muted}; }
QLabel#smallMuted { color: ${text_muted}; font-size: 11px; }
QLabel#statusText { color: ${text_secondary}; font-size: 12px; }
QLabel#homeValue { font-size: 15px; font-weight: 600; color: ${text_strong}; }
QLabel#homeLabel {
    font-size: 10px; font-weight: 700; letter-spacing: 1.4px; color: ${text_muted};
}
QLabel#detailMuted { color: ${text_muted}; font-size: 12px; }
QLabel#detailOk { color: ${success}; font-size: 12px; }
QLabel#detailWarn { color: ${warning}; font-size: 12px; }
QLabel#detailError { color: ${error}; font-size: 12px; }
QLabel#statusDot { font-size: 13px; color: ${text_muted}; }
QLabel#statusDot[state="ok"] { color: ${text}; }
QLabel#statusDot[state="warn"] { color: ${warning}; }
QLabel#statusDot[state="error"] { color: ${error}; }
QLabel#statusDot[state="idle"] { color: ${text_muted}; }
QLabel#backendStatus { color: ${text_muted}; font-size: 11px; }
QLabel#enhancementState { color: ${text_muted}; font-size: 13px; font-weight: 700; letter-spacing: 1px; }
QLabel#enhancementState[active="true"] { color: ${text}; }
QLabel#toggleState { color: ${text_muted}; font-size: 11px; font-weight: 700; letter-spacing: 2px; }
QLabel#toggleState[active="true"] { color: ${text}; }
QLabel#shortcutKey {
    color: ${text_secondary}; font-size: 11px; font-weight: 600;
    background-color: ${button_bg}; border: 1px solid ${button_border};
    border-radius: 6px; padding: 2px 7px;
}
QLabel#shortcutName { color: ${text_secondary}; font-size: 12px; }
QLabel#errorBanner {
    background-color: ${error_bg}; border: 1px solid ${error_border};
    border-radius: 12px; color: ${error}; padding: 10px 14px; font-size: 12px;
}

/* Glass panels are painted by GlassPanel / VerticalEQBand / ProfileButton.
   Transparent borders preserve the contents geometry while custom paint owns
   the visible surface. */
QFrame#panel, QFrame#eqPanel, QFrame#enhancementCard {
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 18px;
}
QFrame#enhancementCard { border-radius: 20px; }

QWidget#sidebar {
    background-color: ${sidebar_bg};
    border-right: 1px solid ${sidebar_border};
}

QPushButton {
    background-color: ${button_bg};
    border: 1px solid ${button_border};
    border-radius: 11px;
    padding: 8px 14px;
    font-weight: 600;
    color: ${button_text};
}
QPushButton:hover { background-color: ${button_hover}; border-color: ${button_hover_border}; }
QPushButton:pressed { background-color: ${button_pressed}; }
QPushButton:disabled { color: ${text_faint}; background-color: ${button_bg}; border-color: ${button_border}; }
QPushButton:checked {
    background-color: ${accent}; color: ${accent_text}; border-color: ${accent};
}
QPushButton#profileButton,
QPushButton#profileButton:hover,
QPushButton#profileButton:pressed,
QPushButton#profileButton:checked {
    text-align: left;
    background-color: transparent;
    border: none;
    border-radius: 14px;
    padding: 12px 14px;
}
QPushButton#navButton {
    text-align: left;
    background-color: transparent;
    border: none;
    border-left: 2px solid transparent;
    border-radius: 9px;
    padding: 9px 12px;
    font-size: 13px;
    font-weight: 600;
    color: ${nav_text};
}
QPushButton#navButton:hover { background-color: ${nav_hover}; color: ${text}; }
QPushButton#navButton:checked {
    background-color: ${nav_checked};
    border-left: 2px solid ${accent};
    color: ${nav_text_checked};
}
QPushButton#themeButton {
    text-align: left;
    background-color: transparent;
    border: 1px solid ${button_border};
    border-radius: 9px;
    padding: 7px 10px;
    color: ${text_secondary};
    font-size: 11px;
    font-weight: 600;
}
QPushButton#themeButton:hover { background-color: ${nav_hover}; color: ${text}; }
QPushButton#chipButton {
    border-radius: 16px;
    padding: 6px 14px;
    font-size: 12px;
}
QPushButton#dangerButton:hover { border-color: ${error_border}; color: ${error}; }

QComboBox {
    background-color: ${input_bg};
    border: 1px solid ${input_border};
    border-radius: 11px;
    padding: 8px 32px 8px 12px;
    min-height: 20px;
    color: ${text};
}
QComboBox:hover { border-color: ${input_hover_border}; }
QComboBox::drop-down { border: none; width: 26px; }
QComboBox::down-arrow {
    image: none; width: 0; height: 0;
}
QComboBox QAbstractItemView {
    background-color: ${panel_top};
    border: 1px solid ${input_border};
    border-radius: 10px;
    selection-background-color: ${selection_bg};
    selection-color: ${selection_text};
    padding: 6px;
    outline: none;
}

/* Slider sub-control geometry is declared here so QSlider hit-testing and the
   custom SilverSlider painting share the same rectangles. */
QSlider::groove:horizontal { background-color: transparent; height: 6px; border-radius: 3px; }
QSlider::handle:horizontal {
    background-color: transparent; width: 18px; height: 18px;
    margin: -6px 0; border-radius: 9px; border: none;
}
QSlider::groove:vertical { background-color: transparent; width: 6px; border-radius: 3px; }
QSlider::handle:vertical {
    background-color: transparent; height: 16px; width: 26px;
    margin: 0 -8px; border-radius: 9px; border: none;
}

QScrollArea { border: none; background: transparent; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 4px 2px 4px 0; }
QScrollBar::handle:vertical {
    background: ${track_mid}; border-radius: 5px; min-height: 40px;
}
QScrollBar::handle:vertical:hover { background: ${text_faint}; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }
QScrollBar:horizontal { background: transparent; height: 10px; }
QScrollBar::handle:horizontal {
    background: ${track_mid}; border-radius: 5px; min-width: 40px;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }

QWidget#eqBand {
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 12px;
}

QLineEdit, QPlainTextEdit, QTextEdit {
    background-color: ${input_bg};
    border: 1px solid ${input_border};
    border-radius: 9px;
    padding: 7px 10px;
    color: ${text};
    selection-background-color: ${selection_bg};
    selection-color: ${selection_text};
}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus {
    border-color: ${input_hover_border};
}

QListWidget {
    background-color: transparent;
    border: 1px solid ${input_border};
    border-radius: 12px;
    padding: 5px;
    outline: none;
}
QListWidget::item {
    color: ${text_secondary};
    border-radius: 8px;
    padding: 8px 10px;
}
QListWidget::item:hover { background-color: ${nav_hover}; color: ${text}; }
QListWidget::item:selected {
    background-color: ${selection_bg}; color: ${selection_text};
}

QDialog { background-color: ${window_mid}; }
QMessageBox { background-color: ${window_mid}; }
QMenu {
    background-color: ${panel_top};
    border: 1px solid ${input_border};
    border-radius: 10px;
    padding: 5px;
}
QMenu::item { padding: 6px 18px; border-radius: 6px; }
QMenu::item:selected { background-color: ${selection_bg}; color: ${selection_text}; }
QMenu::separator { height: 1px; background: ${input_border}; margin: 4px 8px; }

QToolTip {
    background-color: ${panel_top}; color: ${text};
    border: 1px solid ${input_border}; border-radius: 8px; padding: 6px 10px;
}
QStatusBar { background: transparent; color: ${text_muted}; border: none; }
"""
)


def build_qss(tokens: ThemeTokens) -> str:
    values = {
        field: (str(getattr(tokens, field)).lower()
                if isinstance(getattr(tokens, field), str) and
                str(getattr(tokens, field)).startswith("#")
                else getattr(tokens, field))
        for field in tokens.__dataclass_fields__
    }
    return _QSS.substitute(values)


class ThemeManager(QObject):
    """Applies theme tokens to the application and follows the desktop.

    ``mode`` is one of ``system``/``dark``/``light``.  In system mode the
    desktop colour scheme is read from Qt's style hints, which are backed by
    the freedesktop portal / desktop settings on Wayland.  When the hint
    changes the theme is re-applied without restarting.
    """

    changed = Signal(object)

    def __init__(self, app: QApplication, mode: str = "system"):
        super().__init__(app)
        self.app = app
        self._mode = mode if mode in THEME_MODES else "system"
        hints = app.styleHints()
        if hasattr(hints, "colorSchemeChanged"):
            hints.colorSchemeChanged.connect(self._on_system_scheme_changed)
        self._apply()

    @property
    def mode(self) -> str:
        return self._mode

    def resolved_tokens(self) -> ThemeTokens:
        if self._mode == "dark":
            return DARK
        if self._mode == "light":
            return LIGHT
        return self._system_tokens()

    def _system_tokens(self) -> ThemeTokens:
        hints = self.app.styleHints()
        try:
            scheme = hints.colorScheme()
        except Exception:
            scheme = Qt.ColorScheme.Unknown
        if scheme == Qt.ColorScheme.Light:
            return LIGHT
        if scheme == Qt.ColorScheme.Dark:
            return DARK
        # Unknown scheme: prefer the darkest sane default.
        return DARK

    def set_mode(self, mode: str) -> None:
        mode = mode if mode in THEME_MODES else "system"
        if mode == self._mode:
            self._apply()
            return
        self._mode = mode
        self._apply()

    def _on_system_scheme_changed(self, _scheme) -> None:
        if self._mode == "system":
            self._apply()

    def _apply(self) -> None:
        tokens = self.resolved_tokens()
        set_current_tokens(tokens)
        self.app.setStyleSheet(build_qss(tokens))
        self.changed.emit(tokens)
