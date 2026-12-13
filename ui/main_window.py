"""Sonance main window.

The window is a small application shell: a persistent sidebar selects one of
six pages (Home, Equalizer, Effects, Profiles, Output, Settings) while the
content area renders the real controls.  Every control is still wired to the
same backend operations as before:

* enhancement toggle -> EasyEffects service + generated preset + bypass
* profiles / tone / EQ -> regenerated EasyEffects preset (debounced)
* output selector -> pactl default sink + EasyEffects output device
* master volume -> pactl sink volume (capped at 100%), mute -> pactl

Preset import/export and the theme preference are stored in the same atomic
settings file as the audio state.
"""

from __future__ import annotations

import copy
from pathlib import Path

from PySide6.QtCore import QEasingCurve, Qt, QTimer, QUrl, QVariantAnimation
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFileDialog,
    QFrame,
    QGraphicsOpacityEffect,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from audio.easyeffects import PLUGIN_INSTALL_HINT, EasyEffectsBackend
from audio.pipewire import PipeWireClient
from audio.runner import BackendError
from core import notifications, startup
from core.presets import PresetError, read_preset_file, write_preset_file
from core.settings import SettingsStore
from profiles.profiles import (
    BAND_LABELS,
    BUILTIN_PROFILES,
    EQ_PRESETS,
    PROFILE_NAMES,
    clamp_gain,
)
from ui.theme import THEME_LABELS, THEME_MODES, ThemeManager
from ui.widgets import (
    DecibelSlider,
    GlassComboBox,
    GlassPanel,
    ProfileButton,
    SilverSlider,
    ToggleSwitch,
    VerticalEQBand,
)

APP_VERSION = "0.3.0"
PAGES = ("Home", "Equalizer", "Effects", "Profiles", "Output", "Settings")
PRESET_FILTER = "Sonance preset (*.json);;JSON files (*.json);;All files (*)"


class MainWindow(QMainWindow):
    def __init__(
        self,
        pw: PipeWireClient | None = None,
        ee: EasyEffectsBackend | None = None,
        store: SettingsStore | None = None,
    ):
        super().__init__()
        self.setWindowTitle(f"Sonance {APP_VERSION}")
        self.resize(1220, 820)
        self.setMinimumSize(980, 660)

        self.pw = pw or PipeWireClient()
        self.ee = ee or EasyEffectsBackend(self.pw)
        self.store = store or SettingsStore()
        self.settings = self.store.load()
        if self.store.last_error:
            self._initial_error = self.store.last_error
        else:
            self._initial_error = ""

        self._current_sink = ""
        self._device_names: list[str] = []
        self._active_preset = ""
        self._last_builtin_profile = (
            self.settings.profile
            if self.settings.profile in BUILTIN_PROFILES else "Music")
        self._backend_snapshot = None
        self._refreshing_presets = False

        self._app = QApplication.instance()
        self._theme_manager = ThemeManager(self._app, self.settings.theme)
        self._theme_manager.changed.connect(self._on_theme_changed)

        self._apply_timer = QTimer(self)
        self._apply_timer.setSingleShot(True)
        self._apply_timer.setInterval(350)
        self._apply_timer.timeout.connect(self._apply_enhancement_now)

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(300)
        self._save_timer.timeout.connect(self._save_settings)

        self._volume_timer = QTimer(self)
        self._volume_timer.setSingleShot(True)
        self._volume_timer.setInterval(120)
        self._volume_timer.timeout.connect(self._apply_volume)

        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(3000)
        self._poll_timer.timeout.connect(self._poll)

        self._build_ui()
        self._install_shortcuts()
        self._refresh_controls_from_settings()
        self._sync_theme_controls()
        self._refresh_preset_list()
        self._populate_devices()
        self._update_backend_status()
        self._update_enhancement_texts()
        self._show_page("Home")
        if self._initial_error:
            self._show_error(self._initial_error)
        self._poll_timer.start()
        if self.settings.enabled:
            QTimer.singleShot(600, self._apply_enhancement_now)

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("centralRoot")
        self.setCentralWidget(central)

        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_sidebar())

        main = QWidget()
        self._main_area = main
        main_layout = QVBoxLayout(main)
        main_layout.setContentsMargins(30, 24, 30, 18)
        main_layout.setSpacing(13)

        self._error_banner = QLabel("")
        self._error_banner.setObjectName("errorBanner")
        self._error_banner.setWordWrap(True)
        self._error_banner.hide()
        main_layout.addWidget(self._error_banner)

        self._pages = QStackedWidget()
        self._pages.addWidget(self._build_home_page())
        self._pages.addWidget(self._build_equalizer_page())
        self._pages.addWidget(self._build_effects_page())
        self._pages.addWidget(self._build_profiles_page())
        self._pages.addWidget(self._build_output_page())
        self._pages.addWidget(self._build_settings_page())
        main_layout.addWidget(self._pages, 1)
        main_layout.addLayout(self._build_footer())

        root.addWidget(main, 1)

        fade = QGraphicsOpacityEffect(main)
        fade.setOpacity(0.0)
        main.setGraphicsEffect(fade)
        animation = QVariantAnimation(self)
        animation.setDuration(320)
        animation.setStartValue(0.0)
        animation.setEndValue(1.0)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.valueChanged.connect(lambda v: fade.setOpacity(float(v)))

        def finish_fade() -> None:
            # Leaving a QGraphicsOpacityEffect attached forces the whole page
            # through an offscreen pixmap on every repaint.  Drop it once the
            # short entrance animation is over so painting stays crisp.
            fade.setOpacity(1.0)
            main.setGraphicsEffect(None)
            self._fade_effect = None

        animation.finished.connect(finish_fade)
        self._fade_effect = fade
        animation.start()
        self._fade_animation = animation

    def _build_sidebar(self) -> QWidget:
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(214)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(16, 22, 14, 18)
        layout.setSpacing(5)

        brand = QLabel("SONANCE")
        brand.setObjectName("navBrand")
        layout.addWidget(brand)
        subtitle = QLabel("Linux Audio Enhancement")
        subtitle.setObjectName("navSubtitle")
        layout.addWidget(subtitle)
        pill_row = QHBoxLayout()
        pill_row.setContentsMargins(0, 8, 0, 4)
        pill = QLabel(f"v{APP_VERSION}")
        pill.setObjectName("versionPill")
        pill_row.addWidget(pill)
        pill_row.addStretch()
        layout.addLayout(pill_row)

        section = QLabel("WORKSPACE")
        section.setObjectName("navSection")
        section.setContentsMargins(4, 12, 0, 3)
        layout.addWidget(section)

        self._nav_buttons: dict[str, QPushButton] = {}
        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)
        for name in PAGES:
            button = QPushButton(name)
            button.setObjectName("navButton")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(
                lambda _checked=False, page=name: self._show_page(page))
            self._nav_group.addButton(button)
            self._nav_buttons[name] = button
            layout.addWidget(button)

        layout.addStretch()

        self._theme_quick = QPushButton("Theme · Follow system")
        self._theme_quick.setObjectName("themeButton")
        self._theme_quick.setCursor(Qt.CursorShape.PointingHandCursor)
        self._theme_quick.setToolTip("Cycle theme: follow system → dark → light")
        self._theme_quick.clicked.connect(self._cycle_theme)
        layout.addWidget(self._theme_quick)

        status_row = QHBoxLayout()
        status_row.setContentsMargins(2, 12, 0, 0)
        status_row.setSpacing(5)
        self._status_dot = QLabel("●")
        self._status_dot.setObjectName("statusDot")
        self._status_dot.setProperty("state", "idle")
        status_row.addWidget(self._status_dot, 0, Qt.AlignmentFlag.AlignTop)
        self._backend_status = QLabel("Checking audio backend…")
        self._backend_status.setObjectName("backendStatus")
        self._backend_status.setWordWrap(True)
        status_row.addWidget(self._backend_status, 1)
        layout.addLayout(status_row)

        made = QLabel("Independent · PipeWire DSP")
        made.setObjectName("navSubtitle")
        made.setContentsMargins(2, 8, 0, 0)
        layout.addWidget(made)
        return sidebar

    def _new_page(self, title: str, subtitle: str) -> tuple[QScrollArea, QVBoxLayout]:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        content = QWidget()
        content.setObjectName("page")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 12, 14)
        layout.setSpacing(16)
        header = QVBoxLayout()
        header.setSpacing(3)
        title_label = QLabel(title)
        title_label.setObjectName("pageTitle")
        header.addWidget(title_label)
        subtitle_label = QLabel(subtitle)
        subtitle_label.setObjectName("pageSubtitle")
        subtitle_label.setWordWrap(True)
        header.addWidget(subtitle_label)
        layout.addLayout(header)
        scroll.setWidget(content)
        return scroll, layout

    def _build_home_page(self) -> QWidget:
        page, layout = self._new_page(
            "Sound, your way.",
            "Independent PipeWire DSP enhancement for Linux, built on EasyEffects "
            "and WirePlumber. Not affiliated with or endorsed by Dolby.",
        )
        layout.addWidget(self._build_enhancement_card())

        self._home_device_value = QLabel("—")
        self._home_profile_value = QLabel("—")
        self._home_processing_value = QLabel("—")
        self._home_eq_value = QLabel("—")
        summary = GlassPanel(prominence=0.14)
        summary_layout = QVBoxLayout(summary)
        summary_layout.setContentsMargins(22, 16, 22, 18)
        summary_layout.setSpacing(11)
        summary_layout.addWidget(self._panel_title("CURRENT SETUP"))
        stats = QHBoxLayout()
        stats.setSpacing(28)
        for caption, value in (
            ("OUTPUT", self._home_device_value),
            ("PROFILE", self._home_profile_value),
            ("EQUALIZER", self._home_eq_value),
            ("PROCESSING", self._home_processing_value),
        ):
            stats.addLayout(self._home_stat(caption, value), 1)
        summary_layout.addLayout(stats)
        layout.addWidget(summary)

        jump = QHBoxLayout()
        jump.setSpacing(8)
        caption = QLabel("GO TO")
        caption.setObjectName("panelTitle")
        jump.addWidget(caption)
        jump.addSpacing(6)
        for label, page_name in (
            ("Equalizer", "Equalizer"),
            ("Profiles", "Profiles"),
            ("Output", "Output"),
            ("Effects", "Effects"),
            ("Settings", "Settings"),
        ):
            button = QPushButton(label)
            button.setObjectName("chipButton")
            button.clicked.connect(
                lambda _checked=False, target=page_name: self._show_page(target))
            jump.addWidget(button)
        jump.addStretch()
        layout.addLayout(jump)
        layout.addStretch()
        return page

    @staticmethod
    def _home_stat(caption_text: str, value: QLabel) -> QVBoxLayout:
        box = QVBoxLayout()
        box.setSpacing(3)
        caption = QLabel(caption_text)
        caption.setObjectName("homeLabel")
        box.addWidget(caption)
        value.setObjectName("homeValue")
        value.setWordWrap(True)
        value.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        box.addWidget(value)
        return box

    def _build_equalizer_page(self) -> QWidget:
        page, layout = self._new_page(
            "Equalizer",
            "Ten parametric bands from 31 Hz to 16 kHz. Tone controls feed the "
            "same curve, and the 0 dB line is always the centre reference.",
        )
        layout.addWidget(self._build_eq_panel())
        layout.addWidget(self._build_tone_panel())
        layout.addStretch()
        return page

    def _build_effects_page(self) -> QWidget:
        page, layout = self._new_page(
            "Audio Effects",
            "Only processing that the installed EasyEffects graph actually runs is "
            "shown here. Unsupported effects are deliberately omitted rather than "
            "represented by dead switches.",
        )
        self._effects_eq_value = QLabel("—")
        self._effects_bass_value = QLabel("—")
        self._effects_limiter_value = QLabel("—")

        chain = GlassPanel(prominence=0.32)
        chain_layout = QVBoxLayout(chain)
        chain_layout.setContentsMargins(22, 18, 22, 20)
        chain_layout.setSpacing(10)
        header = QHBoxLayout()
        header.addWidget(self._panel_title("PROCESSING CHAIN"))
        header.addStretch()
        self._effects_state = QLabel("BYPASSED")
        self._effects_state.setObjectName("toggleState")
        self._effects_state.setProperty("active", "false")
        header.addWidget(self._effects_state, 0, Qt.AlignmentFlag.AlignVCenter)
        chain_layout.addLayout(header)
        self._effects_chain = QLabel("")
        self._effects_chain.setObjectName("smallMuted")
        self._effects_chain.setWordWrap(True)
        chain_layout.addWidget(self._effects_chain)
        chain_layout.addWidget(self._divider())

        stages = (
            ("10-Band Equalizer", self._effects_eq_value,
             "Ten parametric bell filters from 31 Hz to 16 kHz. The anti-clipping "
             "preamp rides on the equalizer output stage."),
            ("Harmonic Bass Enhancer", self._effects_bass_value,
             "Calf harmonic enhancement driven by the Bass tone control. It is "
             "bypassed at 0 dB and below, so a flat signal is never coloured."),
            ("Peak Limiter", self._effects_limiter_value,
             "LSP peak limiter at the end of the chain, protecting the output after "
             "EQ and bass boost."),
        )
        for index, (title, value, detail) in enumerate(stages, start=1):
            chain_layout.addWidget(self._effect_stage(index, title, value, detail))
            if index < len(stages):
                chain_layout.addWidget(self._divider())

        chain_layout.addSpacing(4)
        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        eq_button = QPushButton("Open Equalizer")
        eq_button.setObjectName("chipButton")
        eq_button.clicked.connect(lambda: self._show_page("Equalizer"))
        buttons.addWidget(eq_button)
        profiles_button = QPushButton("Open Profiles")
        profiles_button.setObjectName("chipButton")
        profiles_button.clicked.connect(lambda: self._show_page("Profiles"))
        buttons.addWidget(profiles_button)
        buttons.addStretch()
        chain_layout.addLayout(buttons)
        layout.addWidget(chain)

        note = QLabel(
            "The chain is rebuilt whenever the profile, tone controls or EQ change. "
            "Imported presets are validated and clamped before they can reach it."
        )
        note.setObjectName("smallMuted")
        note.setWordWrap(True)
        layout.addWidget(note)

        supported = QLabel(
            "Supported by this backend: 10-band equalizer, Calf bass enhancer and "
            "LSP limiter. Compressor, stereo widening, noise reduction, noise gate, "
            "reverb and voice enhancement are not implemented in Sonance's preset "
            "generator, so they are not exposed."
        )
        supported.setObjectName("smallMuted")
        supported.setWordWrap(True)
        layout.addWidget(supported)
        layout.addStretch()
        return page

    @staticmethod
    def _divider() -> QFrame:
        line = QFrame()
        line.setObjectName("divider")
        line.setFrameShape(QFrame.Shape.NoFrame)
        line.setFixedHeight(1)
        return line

    @staticmethod
    def _effect_stage(index: int, title: str, value: QLabel, detail: str) -> QWidget:
        row = QWidget()
        box = QHBoxLayout(row)
        box.setContentsMargins(0, 9, 0, 9)
        box.setSpacing(16)
        number = QLabel(f"{index:02d}")
        number.setObjectName("homeLabel")
        number.setFixedWidth(24)
        number.setAlignment(
            Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        box.addWidget(number)
        text = QVBoxLayout()
        text.setSpacing(3)
        title_label = QLabel(title)
        title_label.setObjectName("controlTitle")
        text.addWidget(title_label)
        detail_label = QLabel(detail)
        detail_label.setObjectName("smallMuted")
        detail_label.setWordWrap(True)
        text.addWidget(detail_label)
        box.addLayout(text, 1)
        value.setObjectName("homeValue")
        value.setWordWrap(True)
        value.setMinimumWidth(150)
        value.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        box.addWidget(value, 0)
        return row

    def _build_profiles_page(self) -> QWidget:
        page, layout = self._new_page(
            "Profiles & Presets",
            "Built-in profiles are read-only and cannot be deleted. User presets "
            "store a complete tone + EQ curve and can be renamed, duplicated, "
            "exported and imported.",
        )
        layout.addWidget(self._build_profiles_panel())
        layout.addWidget(self._build_presets_panel())
        layout.addStretch()
        return page

    def _build_output_page(self) -> QWidget:
        page, layout = self._new_page(
            "Output",
            "Choose the physical output PipeWire should use. Volume is capped at "
            "100% so Sonance never over-drives the hardware sink.",
        )
        layout.addWidget(self._build_output_panel())
        note = QLabel(
            "When enhancement is on, EasyEffects keeps its virtual sink in front of "
            "the selected hardware output. Turning enhancement off bypasses the DSP "
            "without rerouting application streams."
        )
        note.setObjectName("smallMuted")
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addStretch()
        return page

    def _build_settings_page(self) -> QWidget:
        page, layout = self._new_page(
            "Settings",
            "Appearance, audio behaviour, startup, preset storage, notifications, "
            "shortcuts and diagnostics. Everyday controls stay on their own pages.",
        )
        appearance, appearance_layout = self._section_panel("APPEARANCE")
        theme_row = QHBoxLayout()
        theme_row.setSpacing(12)
        theme_text = QVBoxLayout()
        theme_text.setSpacing(2)
        theme_label = QLabel("Theme")
        theme_label.setObjectName("controlTitle")
        theme_label.setToolTip("Choose a fixed theme or follow the desktop")
        theme_text.addWidget(theme_label)
        theme_note = QLabel(
            "Follow system uses the desktop colour scheme when the compositor "
            "reports it through Qt's platform theme; otherwise Sonance stays dark. "
            "Every change applies immediately and is remembered for the next launch."
        )
        theme_note.setObjectName("smallMuted")
        theme_note.setWordWrap(True)
        theme_text.addWidget(theme_note)
        theme_row.addLayout(theme_text, 1)
        self._theme_combo = GlassComboBox()
        for mode in THEME_MODES:
            self._theme_combo.addItem(THEME_LABELS[mode], mode)
        self._theme_combo.setMinimumWidth(170)
        self._theme_combo.setToolTip("Appearance theme (Ctrl+T cycles)")
        self._theme_combo.currentIndexChanged.connect(self._on_theme_combo_changed)
        theme_row.addWidget(self._theme_combo, 0, Qt.AlignmentFlag.AlignVCenter)
        appearance_layout.addLayout(theme_row)
        layout.addWidget(appearance)

        behaviour, behaviour_layout = self._section_panel("AUDIO BEHAVIOUR")
        resume_row, self._resume_toggle = self._toggle_row(
            "Resume enhancement on launch",
            "When enabled, the saved enhancement state is applied when Sonance "
            "starts. When disabled, Sonance always opens bypassed.",
            self.settings.resume_enhancement,
            self._on_resume_toggled,
        )
        behaviour_layout.addLayout(resume_row)
        confirm_row, self._confirm_toggle = self._toggle_row(
            "Confirm destructive actions",
            "Ask before resetting all settings or deleting a user preset.",
            self.settings.confirm_destructive,
            self._on_confirm_toggled,
        )
        behaviour_layout.addLayout(confirm_row)
        layout.addWidget(behaviour)

        startup_panel, startup_layout = self._section_panel("STARTUP")
        startup_row, self._startup_toggle = self._toggle_row(
            "Launch Sonance at login",
            "Creates a freedesktop autostart entry for this session's desktop.",
            startup.is_enabled(),
            self._on_startup_toggled,
        )
        startup_layout.addLayout(startup_row)
        self._startup_path_label = QLabel(str(startup.autostart_path()))
        self._startup_path_label.setObjectName("smallMuted")
        self._startup_path_label.setWordWrap(True)
        self._startup_path_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse)
        startup_layout.addWidget(self._startup_path_label)
        startup_row_buttons = QHBoxLayout()
        startup_state = QLabel("")
        startup_state.setObjectName("shortcutName")
        self._startup_state_label = startup_state
        startup_row_buttons.addWidget(startup_state, 1)
        open_autostart = QPushButton("Open Autostart Folder")
        open_autostart.setObjectName("chipButton")
        open_autostart.clicked.connect(
            lambda: self._open_folder(
                startup.autostart_path().parent, "Startup"))
        startup_row_buttons.addWidget(open_autostart)
        startup_layout.addLayout(startup_row_buttons)
        layout.addWidget(startup_panel)

        storage, storage_layout = self._section_panel("PRESET STORAGE")
        self._path_label = QLabel(str(self.store.path))
        self._path_label.setObjectName("smallMuted")
        self._path_label.setWordWrap(True)
        self._path_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse)
        storage_layout.addWidget(self._path_label)
        storage_row = QHBoxLayout()
        open_folder = QPushButton("Open Folder")
        open_folder.setObjectName("chipButton")
        open_folder.clicked.connect(
            lambda: self._open_folder(self.store.path.parent, "Preset storage"))
        storage_row.addWidget(open_folder)
        storage_row.addStretch()
        storage_layout.addLayout(storage_row)
        storage_note = QLabel(
            "Preferences and user presets are written atomically to this file. "
            "Built-in profiles come from the application and are never stored there."
        )
        storage_note.setObjectName("smallMuted")
        storage_note.setWordWrap(True)
        storage_layout.addWidget(storage_note)
        layout.addWidget(storage)

        notifications_panel, notifications_layout = self._section_panel(
            "NOTIFICATIONS")
        notify_row, self._notifications_toggle = self._toggle_row(
            "Desktop notifications",
            "Show a short desktop notification when enhancement is turned on "
            "or off. Errors are always shown inside Sonance.",
            self.settings.notifications,
            self._on_notifications_toggled,
        )
        notifications_layout.addLayout(notify_row)
        notify_status_row = QHBoxLayout()
        self._notification_status = QLabel(
            "notify-send found — notifications are ready."
            if notifications.available()
            else "notify-send not found. Install libnotify to enable notifications."
        )
        self._notification_status.setObjectName(
            "shortcutName" if notifications.available() else "detailWarn")
        self._notification_status.setWordWrap(True)
        notify_status_row.addWidget(self._notification_status, 1)
        self._test_notification = QPushButton("Send Test")
        self._test_notification.setObjectName("chipButton")
        self._test_notification.setEnabled(notifications.available())
        self._test_notification.setToolTip(
            "Send one real desktop notification through notify-send")
        self._test_notification.clicked.connect(self._send_test_notification)
        notify_status_row.addWidget(self._test_notification)
        notifications_layout.addLayout(notify_status_row)
        layout.addWidget(notifications_panel)

        shortcuts, shortcuts_layout = self._section_panel("KEYBOARD SHORTCUTS")
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(7)
        shortcuts_list = (
            ("Ctrl+1 … Ctrl+6", "Switch page"),
            ("Ctrl+E", "Toggle enhancement"),
            ("Ctrl+M", "Mute or unmute output"),
            ("Ctrl+R", "Refresh output devices"),
            ("Ctrl+S", "Save current state as a preset"),
            ("Ctrl+T", "Cycle theme"),
            ("Ctrl+Q", "Quit Sonance"),
        )
        for index, (key, name) in enumerate(shortcuts_list):
            key_label = QLabel(key)
            key_label.setObjectName("shortcutKey")
            key_label.setSizePolicy(
                QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
            name_label = QLabel(name)
            name_label.setObjectName("shortcutName")
            grid.addWidget(key_label, index, 0)
            grid.addWidget(name_label, index, 1)
        grid.setColumnStretch(1, 1)
        shortcuts_layout.addLayout(grid)
        layout.addWidget(shortcuts)

        about, about_layout = self._section_panel("ABOUT SONANCE")
        about_title = QLabel(f"Sonance {APP_VERSION}")
        about_title.setObjectName("controlTitle")
        about_layout.addWidget(about_title)
        self._about_backend = QLabel("Backend status not checked yet.")
        self._about_backend.setObjectName("smallMuted")
        self._about_backend.setWordWrap(True)
        about_layout.addWidget(self._about_backend)
        disclaimer = QLabel(
            "Independent project. Built on EasyEffects, LSP and Calf plugins, "
            "PipeWire and WirePlumber. Not affiliated with or endorsed by Dolby."
        )
        disclaimer.setObjectName("smallMuted")
        disclaimer.setWordWrap(True)
        about_layout.addWidget(disclaimer)
        layout.addWidget(about)
        layout.addStretch()
        self._refresh_startup_controls()
        return page

    def _toggle_row(
        self,
        title: str,
        note: str,
        checked: bool,
        slot,
    ) -> tuple[QHBoxLayout, ToggleSwitch]:
        row = QHBoxLayout()
        row.setSpacing(16)
        text = QVBoxLayout()
        text.setSpacing(2)
        title_label = QLabel(title)
        title_label.setObjectName("controlTitle")
        text.addWidget(title_label)
        note_label = QLabel(note)
        note_label.setObjectName("smallMuted")
        note_label.setWordWrap(True)
        text.addWidget(note_label)
        row.addLayout(text, 1)
        toggle = ToggleSwitch(checked)
        toggle.setAccessibleName(title)
        toggle.setAccessibleDescription(note)
        toggle.setToolTip(note)
        toggle.toggled.connect(slot)
        row.addWidget(toggle, 0, Qt.AlignmentFlag.AlignVCenter)
        return row, toggle

    @staticmethod
    def _section_panel(title: str) -> tuple[GlassPanel, QVBoxLayout]:
        panel = GlassPanel(prominence=0.22)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(20, 16, 20, 18)
        layout.setSpacing(9)
        caption = QLabel(title)
        caption.setObjectName("panelTitle")
        layout.addWidget(caption)
        return panel, layout

    def _build_enhancement_card(self) -> QFrame:
        card = GlassPanel(radius=20.0, prominence=1.0)
        card.setObjectName("enhancementCard")
        layout = QHBoxLayout(card)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(20)

        texts = QVBoxLayout()
        texts.setSpacing(3)
        title = QLabel("Sonance Enhancement")
        title.setObjectName("cardTitle")
        texts.addWidget(title)
        self._enhancement_state = QLabel("Enhancement OFF")
        self._enhancement_state.setObjectName("enhancementState")
        self._enhancement_state.setProperty("active", "false")
        texts.addWidget(self._enhancement_state)
        self._enhancement_detail = QLabel("")
        self._enhancement_detail.setObjectName("detailMuted")
        self._enhancement_detail.setWordWrap(True)
        texts.addWidget(self._enhancement_detail)
        layout.addLayout(texts, 1)

        toggle_box = QVBoxLayout()
        toggle_box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._toggle = ToggleSwitch(False)
        self._toggle.setToolTip("Enable or bypass Sonance processing")
        self._toggle.toggled.connect(self._on_enhancement_toggled)
        toggle_box.addWidget(self._toggle, 0, Qt.AlignmentFlag.AlignCenter)
        self._toggle_state_label = QLabel("OFF")
        self._toggle_state_label.setObjectName("toggleState")
        self._toggle_state_label.setProperty("active", "false")
        self._toggle_state_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        toggle_box.addWidget(self._toggle_state_label)
        layout.addLayout(toggle_box)
        return card

    def _build_profiles_panel(self) -> QFrame:
        panel = GlassPanel()
        panel.setObjectName("panel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(20, 16, 20, 20)
        layout.setSpacing(12)
        layout.addWidget(self._panel_title("PROFILES"))

        self._profile_group = QButtonGroup(self)
        self._profile_group.setExclusive(True)
        self._profile_buttons: dict[str, ProfileButton] = {}
        grid = QGridLayout()
        grid.setSpacing(10)
        descriptions = {
            name: profile.description for name, profile in BUILTIN_PROFILES.items()
        }
        descriptions["Custom"] = (
            "Your own saved settings — created automatically when you move any slider.")
        for col, name in enumerate(PROFILE_NAMES):
            button = ProfileButton(name, descriptions[name])
            button.clicked.connect(
                lambda _checked=False, n=name: self._on_profile_selected(n))
            self._profile_group.addButton(button)
            self._profile_buttons[name] = button
            grid.addWidget(button, 0, col)
        layout.addLayout(grid)

        footer = QHBoxLayout()
        footer.setSpacing(10)
        self._profile_hint = QLabel(
            "Built-in profiles are protected and always keep their shipped curve. "
            "Custom follows your latest slider changes.")
        self._profile_hint.setObjectName("smallMuted")
        self._profile_hint.setWordWrap(True)
        footer.addWidget(self._profile_hint, 1)
        self._reset_profile_button = QPushButton("Restore Built-in")
        self._reset_profile_button.setObjectName("chipButton")
        self._reset_profile_button.clicked.connect(self._reset_builtin_profile)
        footer.addWidget(self._reset_profile_button, 0)
        layout.addLayout(footer)
        return panel

    def _refresh_profile_reset_state(self) -> None:
        if not hasattr(self, "_reset_profile_button"):
            return
        name = self._last_builtin_profile
        profile = BUILTIN_PROFILES[name]
        differs = (
            self.settings.profile != name
            or self.settings.state.sanitized().to_dict()
            != profile.state.sanitized().to_dict()
        )
        self._reset_profile_button.setText(f"Restore {name}")
        self._reset_profile_button.setEnabled(differs)
        self._reset_profile_button.setToolTip(
            f"Restore the {name} profile's shipped curve"
            if differs else
            f"{name} already matches its shipped curve")

    def _reset_builtin_profile(self) -> None:
        name = self._last_builtin_profile
        profile = BUILTIN_PROFILES.get(name)
        if profile is None:
            return
        self.settings.state = profile.state.sanitized()
        self.settings.profile = name
        self._active_preset = ""
        self._profile_buttons[name].setChecked(True)
        self._refresh_tone_sliders()
        self._refresh_eq_sliders()
        self._update_preset_dirty()
        self._refresh_profile_reset_state()
        self._set_status(f"{name} profile restored to its default curve")
        if self.settings.enabled:
            self._apply_enhancement_now()
        else:
            self._schedule_save()
            self._update_home_summary()
            self._update_effects_summary()

    def _build_presets_panel(self) -> QFrame:
        panel = GlassPanel(prominence=0.18)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(20, 16, 20, 18)
        layout.setSpacing(10)

        header = QHBoxLayout()
        header.addWidget(self._panel_title("USER PRESETS"))
        header.addStretch()
        self._preset_count = QLabel("0 saved")
        self._preset_count.setObjectName("smallMuted")
        header.addWidget(self._preset_count)
        layout.addLayout(header)

        self._preset_list = QListWidget()
        self._preset_list.setMinimumHeight(132)
        self._preset_list.setToolTip(
            "Select a preset to apply it. Built-in profiles above stay read-only.")
        self._preset_list.itemSelectionChanged.connect(
            self._on_preset_selection_changed)
        layout.addWidget(self._preset_list)

        self._preset_empty = QLabel(
            "No user presets yet. Move a slider, then choose “Save Current” to "
            "keep that curve."
        )
        self._preset_empty.setObjectName("smallMuted")
        self._preset_empty.setWordWrap(True)
        layout.addWidget(self._preset_empty)

        row_one = QHBoxLayout()
        row_one.setSpacing(8)
        for label, slot in (
            ("Save Current", self._save_current_preset),
            ("Rename", self._rename_preset),
            ("Duplicate", self._duplicate_preset),
            ("Delete", self._delete_preset),
        ):
            button = QPushButton(label)
            button.setObjectName(
                "dangerButton" if label == "Delete" else "chipButton")
            button.clicked.connect(slot)
            row_one.addWidget(button)
        row_one.addStretch()
        layout.addLayout(row_one)

        row_two = QHBoxLayout()
        row_two.setSpacing(8)
        import_button = QPushButton("Import…")
        import_button.setObjectName("chipButton")
        import_button.clicked.connect(self._import_preset)
        row_two.addWidget(import_button)
        export_button = QPushButton("Export Selected…")
        export_button.setObjectName("chipButton")
        export_button.clicked.connect(self._export_selected_preset)
        row_two.addWidget(export_button)
        export_current = QPushButton("Export Current…")
        export_current.setObjectName("chipButton")
        export_current.clicked.connect(self._export_current_preset)
        row_two.addWidget(export_current)
        row_two.addStretch()
        layout.addLayout(row_two)

        note = QLabel(
            "Imports are validated as JSON and clamped to the supported ranges. "
            "Existing presets are never overwritten silently."
        )
        note.setObjectName("smallMuted")
        note.setWordWrap(True)
        layout.addWidget(note)
        return panel

    def _build_tone_panel(self) -> QFrame:
        panel = GlassPanel(prominence=0.25)
        panel.setObjectName("panel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(20, 16, 20, 18)
        layout.setSpacing(14)
        layout.addWidget(self._panel_title("TONE"))

        self._tone_sliders: dict[str, DecibelSlider] = {}
        for key, label in (("bass", "Bass"), ("mid", "Midrange"), ("treble", "Treble")):
            slider = DecibelSlider(label)
            slider.valueChanged.connect(
                lambda db, k=key: self._on_tone_changed(k, db))
            self._tone_sliders[key] = slider
            layout.addWidget(slider)

        note = QLabel(
            "The Bass control also drives the harmonic Bass Enhancer in the "
            "processing chain. Double-click any slider to return it to flat."
        )
        note.setObjectName("smallMuted")
        note.setWordWrap(True)
        layout.addWidget(note)
        return panel

    def _build_output_panel(self) -> QFrame:
        panel = GlassPanel(prominence=0.25)
        panel.setObjectName("panel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(20, 16, 20, 18)
        layout.setSpacing(14)
        layout.addWidget(self._panel_title("OUTPUT"))

        device_row = QHBoxLayout()
        device_row.setSpacing(8)
        self._device_combo = GlassComboBox()
        self._device_combo.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._device_combo.currentIndexChanged.connect(self._on_device_changed)
        device_row.addWidget(self._device_combo, 1)
        refresh = QPushButton("Refresh")
        refresh.setObjectName("chipButton")
        refresh.setToolTip("Re-scan PipeWire for output devices (Ctrl+R)")
        refresh.clicked.connect(lambda: self._populate_devices(repopulate=True))
        device_row.addWidget(refresh)
        layout.addLayout(device_row)

        self._device_detail = QLabel("")
        self._device_detail.setObjectName("smallMuted")
        self._device_detail.setWordWrap(True)
        layout.addWidget(self._device_detail)

        volume_title_row = QHBoxLayout()
        volume_title = QLabel("Master Volume")
        volume_title.setObjectName("controlTitle")
        volume_title_row.addWidget(volume_title)
        volume_title_row.addStretch()
        self._volume_label = QLabel("70%")
        self._volume_label.setObjectName("valueLabel")
        volume_title_row.addWidget(self._volume_label)
        layout.addLayout(volume_title_row)

        volume_row = QHBoxLayout()
        volume_row.setSpacing(10)
        self._mute_button = QPushButton("Mute")
        self._mute_button.setObjectName("chipButton")
        self._mute_button.setCheckable(True)
        self._mute_button.setToolTip("Mute or unmute the selected output (Ctrl+M)")
        self._mute_button.toggled.connect(self._on_mute_toggled)
        volume_row.addWidget(self._mute_button)
        self._volume_slider = SilverSlider(Qt.Orientation.Horizontal)
        self._volume_slider.setRange(0, 100)
        self._volume_slider.setValue(70)
        self._volume_slider.setToolTip("Hardware output volume, capped at 100%")
        self._volume_slider.valueChanged.connect(self._on_volume_changed)
        volume_row.addWidget(self._volume_slider, 1)
        layout.addLayout(volume_row)
        return panel

    def _build_eq_panel(self) -> QFrame:
        panel = GlassPanel(prominence=0.45)
        panel.setObjectName("eqPanel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(20, 16, 20, 18)
        layout.setSpacing(12)

        header = QHBoxLayout()
        header.addWidget(self._panel_title("10-BAND EQUALIZER"))
        header.addStretch()
        self._preset_dirty_label = QLabel("")
        self._preset_dirty_label.setObjectName("smallMuted")
        self._preset_dirty_label.hide()
        header.addWidget(self._preset_dirty_label)
        header.addSpacing(10)
        range_label = QLabel("-12 dB  …  +12 dB")
        range_label.setObjectName("smallMuted")
        header.addWidget(range_label)
        layout.addLayout(header)

        self._eq_bands: list[VerticalEQBand] = []
        bands_row = QHBoxLayout()
        bands_row.setSpacing(6)
        for index, label in enumerate(BAND_LABELS):
            band = VerticalEQBand(index, label)
            band.valueChanged.connect(self._on_eq_band_changed)
            self._eq_bands.append(band)
            bands_row.addWidget(band, 1)
        layout.addLayout(bands_row)

        chips = QHBoxLayout()
        chips.setSpacing(8)
        for preset_name in EQ_PRESETS:
            chip = QPushButton(preset_name)
            chip.setObjectName("chipButton")
            chip.clicked.connect(
                lambda _c=False, n=preset_name: self._on_eq_preset(n))
            chips.addWidget(chip)
        chips.addStretch()
        reset_eq = QPushButton("Reset EQ")
        reset_eq.setObjectName("chipButton")
        reset_eq.setToolTip("Zero the EQ bands and all tone controls")
        reset_eq.clicked.connect(self._on_reset_eq)
        chips.addWidget(reset_eq)
        layout.addLayout(chips)
        return panel

    def _build_footer(self) -> QHBoxLayout:
        row = QHBoxLayout()
        reset_all = QPushButton("Reset All Settings")
        reset_all.setObjectName("chipButton")
        reset_all.setToolTip("Restore the Music profile and 70% volume")
        reset_all.clicked.connect(self._on_reset_all)
        row.addWidget(reset_all)
        row.addSpacing(16)
        self._status_label = QLabel("Ready")
        self._status_label.setObjectName("statusText")
        self._status_label.setWordWrap(True)
        row.addWidget(self._status_label, 1)
        version = QLabel(f"SONANCE {APP_VERSION}")
        version.setObjectName("muted")
        row.addWidget(version)
        return row

    @staticmethod
    def _panel_title(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("panelTitle")
        return label

    # ------------------------------------------------------------- helpers
    @staticmethod
    def _repolish(widget: QWidget) -> None:
        style = widget.style()
        style.unpolish(widget)
        style.polish(widget)
        widget.update()

    def _set_state(self, widget: QWidget, value: str) -> None:
        if widget.property("state") == value:
            return
        widget.setProperty("state", value)
        self._repolish(widget)

    def _set_active(self, widget: QWidget, active: bool) -> None:
        value = "true" if active else "false"
        if widget.property("active") == value:
            return
        widget.setProperty("active", value)
        self._repolish(widget)

    def _set_detail_style(self, widget: QWidget, name: str) -> None:
        if widget.objectName() == name:
            return
        widget.setObjectName(name)
        self._repolish(widget)

    # -------------------------------------------------------------- pages
    def _show_page(self, name: str) -> None:
        if name not in PAGES:
            return
        self._pages.setCurrentIndex(PAGES.index(name))
        button = self._nav_buttons.get(name)
        if button is not None and not button.isChecked():
            button.setChecked(True)
        if name == "Home":
            self._update_home_summary()
        elif name == "Effects":
            self._update_effects_summary()
        elif name == "Profiles":
            self._refresh_preset_list()
        elif name == "Settings":
            self._update_about()

    def _install_shortcuts(self) -> None:
        for index, name in enumerate(PAGES, start=1):
            shortcut = QShortcut(QKeySequence(f"Ctrl+{index}"), self)
            shortcut.activated.connect(
                lambda page=name: self._show_page(page))
        QShortcut(QKeySequence("Ctrl+E"), self).activated.connect(
            self._shortcut_toggle_enhancement)
        QShortcut(QKeySequence("Ctrl+M"), self).activated.connect(
            self._shortcut_toggle_mute)
        QShortcut(QKeySequence("Ctrl+R"), self).activated.connect(
            lambda: self._populate_devices(repopulate=True))
        QShortcut(QKeySequence("Ctrl+S"), self).activated.connect(
            self._save_current_preset)
        QShortcut(QKeySequence("Ctrl+T"), self).activated.connect(
            self._cycle_theme)
        QShortcut(QKeySequence("Ctrl+Q"), self).activated.connect(self.close)

    def _shortcut_toggle_enhancement(self) -> None:
        self._toggle.setChecked(
            not self._toggle.isChecked(), animate=True, emit=True)

    def _shortcut_toggle_mute(self) -> None:
        if self._mute_button.isEnabled():
            self._mute_button.click()

    # --------------------------------------------------------------- theme
    def _sync_theme_controls(self) -> None:
        mode = self._theme_manager.mode
        if hasattr(self, "_theme_quick"):
            self._theme_quick.setText(f"Theme · {THEME_LABELS[mode]}")
            self._theme_quick.setToolTip(
                "Cycle theme: follow system → dark → light (currently "
                f"{THEME_LABELS[mode]})")
        if hasattr(self, "_theme_combo"):
            self._theme_combo.blockSignals(True)
            index = self._theme_combo.findData(mode)
            if index >= 0:
                self._theme_combo.setCurrentIndex(index)
            self._theme_combo.blockSignals(False)

    def _set_theme_mode(self, mode: str) -> None:
        if mode not in THEME_MODES:
            return
        self.settings.theme = mode
        self._theme_manager.set_mode(mode)
        self._sync_theme_controls()
        self._set_status(f"Theme: {THEME_LABELS[mode]}")
        self._schedule_save()

    def _cycle_theme(self) -> None:
        index = THEME_MODES.index(self._theme_manager.mode)
        self._set_theme_mode(THEME_MODES[(index + 1) % len(THEME_MODES)])

    def _on_theme_combo_changed(self, _index: int) -> None:
        mode = self._theme_combo.currentData()
        if isinstance(mode, str):
            self._set_theme_mode(mode)

    def _on_theme_changed(self, _tokens) -> None:
        self._sync_theme_controls()
        if self.centralWidget() is not None:
            for widget in self.centralWidget().findChildren(QWidget):
                widget.update()
        self._update_home_summary()
        self._update_effects_summary()

    # ------------------------------------------------------------- status
    def _set_status(self, message: str) -> None:
        self._status_label.setText(message)

    def _show_error(self, message: str) -> None:
        self._error_banner.setText(message)
        self._error_banner.show()
        self._status_label.setText(message)
        self._update_enhancement_texts()

    def _clear_error(self) -> None:
        self._error_banner.hide()
        self._error_banner.setText("")

    def _update_backend_status(self) -> None:
        try:
            status = self.ee.status()
        except BackendError:
            status = None
        self._backend_snapshot = status
        if status is None or not status.installed:
            self._set_state(self._status_dot, "warn")
            self._backend_status.setText(
                "EasyEffects not installed — sudo pacman -S easyeffects")
            self._update_about()
            return
        if not status.plugins_ok:
            self._set_state(self._status_dot, "warn")
            self._backend_status.setText("EasyEffects plugins missing — see below")
            self._update_about()
            return
        if status.running:
            self._set_state(self._status_dot, "ok")
            self._backend_status.setText("EasyEffects connected")
        else:
            self._set_state(self._status_dot, "idle")
            self._backend_status.setText("PipeWire • EasyEffects ready")
        self._update_about()

    def _update_about(self) -> None:
        if not hasattr(self, "_about_backend"):
            return
        status = self._backend_snapshot
        if status is None:
            self._about_backend.setText(
                "Backend status not available yet. EasyEffects and PipeWire are "
                "re-checked as the session runs.")
            return
        parts = [
            f"EasyEffects: {'installed' if status.installed else 'missing'}",
        ]
        if status.installed:
            parts.append(f"plugins: {'ready' if status.plugins_ok else 'missing'}")
            parts.append(f"service: {'running' if status.running else 'stopped'}")
        self._about_backend.setText("  ·  ".join(parts))

    def _update_enhancement_texts(self) -> None:
        enabled = self.settings.enabled
        self._enhancement_state.setText(
            "Enhancement ON" if enabled else "Enhancement OFF")
        self._set_active(self._enhancement_state, enabled)
        self._toggle_state_label.setText("ON" if enabled else "OFF")
        self._set_active(self._toggle_state_label, enabled)

        status = self._backend_snapshot
        detail = self._enhancement_detail
        if status is not None and not status.installed:
            detail.setText(
                "EasyEffects is not installed. Run: sudo pacman -S easyeffects "
                "— volume and device controls still work in the meantime.")
            self._set_detail_style(detail, "detailWarn")
        elif status is not None and not status.plugins_ok:
            detail.setText(
                "EasyEffects DSP plugins are missing, so processing cannot start. "
                f"Run: {PLUGIN_INSTALL_HINT}")
            self._set_detail_style(detail, "detailWarn")
        elif enabled and status is not None and status.bypassed:
            detail.setText(
                "EasyEffects reports bypassed processing. Toggle enhancement "
                "off and on to re-apply the generated chain.")
            self._set_detail_style(detail, "detailWarn")
        elif enabled:
            detail.setText(
                f"Processing via EasyEffects • {self._profile_label()} profile • "
                f"output: {self._current_device_short_label()}")
            self._set_detail_style(detail, "detailOk")
        else:
            detail.setText(
                "Bypassed — audio plays unprocessed. Turn on to apply the "
                "selected profile and equalizer.")
            self._set_detail_style(detail, "detailMuted")
        self._update_home_summary()
        self._update_effects_summary()

    def _profile_label(self) -> str:
        if self._active_preset:
            suffix = " · modified" if self._preset_is_modified() else ""
            return f"Custom · {self._active_preset}{suffix}"
        return self.settings.profile

    def _preset_is_modified(self) -> bool:
        name = self._active_preset
        saved = self.settings.user_presets.get(name) if name else None
        if saved is None:
            return False
        return (
            self.settings.state.sanitized().to_dict()
            != saved.sanitized().to_dict()
        )

    def _current_device_short_label(self) -> str:
        index = self._device_combo.currentIndex()
        if index >= 0:
            return self._device_combo.itemText(index)
        return self._current_sink or "default output"

    def _update_home_summary(self) -> None:
        if not hasattr(self, "_home_device_value"):
            return
        self._home_device_value.setText(
            self._current_device_short_label() if self._current_sink else "No output device")
        self._home_profile_value.setText(self._profile_label())
        status = self._backend_snapshot
        if status is None or not status.installed:
            processing = "Unavailable"
        elif not status.plugins_ok:
            processing = "Plugins missing"
        elif not self.settings.enabled:
            processing = "Bypassed"
        elif status.bypassed:
            processing = "Bypassed externally"
        else:
            processing = "Processing on"
        self._home_processing_value.setText(processing)
        peak = max([0.0] + [abs(v) for v in self.settings.state.effective_eq()])
        self._home_eq_value.setText(
            "Flat" if peak < 0.05 else f"±{peak:.1f} dB")

    def _update_effects_summary(self) -> None:
        if not hasattr(self, "_effects_eq_value"):
            return
        state = self.settings.state
        peak = max([0.0] + [abs(v) for v in state.effective_eq()])
        amount = state.bass_enhancer_amount()
        status = self._backend_snapshot
        ready = (
            status is not None and status.installed and status.plugins_ok
        )
        active = ready and self.settings.enabled
        if active and status.bypassed:
            active = False

        if not ready:
            self._effects_state.setText("UNAVAILABLE")
            self._set_active(self._effects_state, False)
            self._effects_eq_value.setText("Unavailable")
            self._effects_bass_value.setText("Unavailable")
            self._effects_limiter_value.setText("Unavailable")
            self._effects_chain.setText(
                "EasyEffects or its LV2 plugins are unavailable, so no DSP "
                "stage is running."
            )
            return
        if not active:
            self._effects_state.setText("BYPASSED")
            self._set_active(self._effects_state, False)
            self._effects_eq_value.setText("Bypassed")
            self._effects_bass_value.setText("Bypassed")
            self._effects_limiter_value.setText("Bypassed")
            if self.settings.enabled and status.bypassed:
                self._effects_chain.setText(
                    "EasyEffects reports its processing as bypassed. Sonance's "
                    "enhancement switch is on, so toggle it off and on to "
                    "re-apply the generated chain."
                )
            else:
                self._effects_chain.setText(
                    "Enhancement is off. The chain below is constructed only when "
                    "you turn enhancement on; nothing is processing audio now."
                )
            return

        self._effects_state.setText("PROCESSING")
        self._set_active(self._effects_state, True)
        self._effects_eq_value.setText(
            "Active · Flat" if peak < 0.05 else f"Active · ±{peak:.1f} dB")
        self._effects_bass_value.setText(
            "Bypassed · 0 dB bass"
            if amount <= 0.0 else
            f"Active · {amount:.1f} / 10")
        self._effects_limiter_value.setText("Active · -1.0 dB threshold")
        self._effects_chain.setText(
            "10-Band EQ (active) → Harmonic Bass Enhancer "
            f"({'active' if amount > 0 else 'bypassed at this Bass setting'}) "
            "→ Limiter (active)"
        )

    # ----------------------------------------------------------- settings
    def _schedule_save(self) -> None:
        self._save_timer.start()

    def _save_settings(self) -> None:
        state = self.settings.state
        self.settings.state = state.sanitized()
        if self.settings.profile == "Custom":
            self.settings.custom_state = copy.deepcopy(self.settings.state)
        if not self.store.save(self.settings):
            self._show_error(self.store.last_error or "Could not save settings.")

    def _mark_custom(self) -> None:
        if self.settings.profile != "Custom":
            self.settings.profile = "Custom"
            self._profile_buttons["Custom"].setChecked(True)
        self.settings.custom_state = copy.deepcopy(self.settings.state.sanitized())
        self._update_preset_dirty()
        self._refresh_profile_reset_state()

    def _update_preset_dirty(self) -> None:
        if not hasattr(self, "_preset_dirty_label"):
            return
        name = self._active_preset
        if not name or name not in self.settings.user_presets:
            self._preset_dirty_label.hide()
            return
        if not self._preset_is_modified():
            self._preset_dirty_label.setText(f"“{name}” · saved")
            self._set_detail_style(self._preset_dirty_label, "smallMuted")
        else:
            self._preset_dirty_label.setText(f"“{name}” · unsaved changes")
            self._set_detail_style(self._preset_dirty_label, "detailWarn")
        self._preset_dirty_label.show()

    def _schedule_apply(self) -> None:
        if self.settings.enabled:
            self._apply_timer.start()

    def _on_confirm_toggled(self, on: bool) -> None:
        self.settings.confirm_destructive = bool(on)
        self._set_status(
            "Destructive actions will ask for confirmation."
            if on else
            "Destructive actions will apply immediately.")
        self._schedule_save()

    def _on_resume_toggled(self, on: bool) -> None:
        self.settings.resume_enhancement = bool(on)
        self._set_status(
            "Enhancement will resume automatically on launch."
            if on else
            "Enhancement will start bypassed on launch.")
        self._schedule_save()

    def _on_notifications_toggled(self, on: bool) -> None:
        self.settings.notifications = bool(on)
        self._set_status(
            "Desktop notifications enabled."
            if on else
            "Desktop notifications disabled.")
        self._schedule_save()

    def _on_startup_toggled(self, on: bool) -> None:
        try:
            startup.set_enabled(bool(on))
        except startup.StartupError as exc:
            self._startup_toggle.set_value_silent(not on)
            QMessageBox.warning(self, "Startup", str(exc))
            self._set_status("Could not update the login autostart entry.")
            return
        self._refresh_startup_controls()
        self._set_status(
            "Sonance will launch at login."
            if on else
            "Sonance will no longer launch at login.")

    def _refresh_startup_controls(self) -> None:
        if not hasattr(self, "_startup_toggle"):
            return
        enabled = startup.is_enabled()
        self._startup_toggle.set_value_silent(enabled)
        self._startup_path_label.setText(str(startup.autostart_path()))
        self._startup_state_label.setText(
            "Enabled — the desktop session will start Sonance."
            if enabled else
            "Not enabled — Sonance starts only when you open it."
        )

    def _notify(self, title: str, body: str) -> None:
        if self.settings.notifications and notifications.available():
            notifications.notify(title, body)

    def _send_test_notification(self) -> None:
        if not notifications.available():
            QMessageBox.information(
                self,
                "Notifications",
                "notify-send is not installed. Install libnotify (for example "
                "with “sudo pacman -S libnotify”) and reopen Settings.",
            )
            return
        if notifications.notify(
            "Sonance",
            "Desktop notifications are working.",
        ):
            self._set_status("Test notification sent.")
        else:
            QMessageBox.warning(
                self,
                "Notifications",
                "The notification could not be started. Check that a "
                "notification daemon is running in this session.",
            )

    def _confirm(self, title: str, text: str) -> bool:
        if not self.settings.confirm_destructive:
            return True
        answer = QMessageBox.question(
            self,
            title,
            text,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return answer == QMessageBox.StandardButton.Yes

    def _open_folder(self, folder: Path, title: str) -> None:
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            QMessageBox.warning(
                self, title, f"Could not create {folder}: {exc}")
            return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))):
            QMessageBox.information(
                self, title, f"The folder is:\n{folder}")

    # --------------------------------------------------------- enhancement
    def _on_enhancement_toggled(self, on: bool) -> None:
        if on:
            self.settings.enabled = True
            if self._apply_enhancement_now():
                self._notify(
                    "Enhancement on",
                    f"{self._profile_label()} profile is processing audio.",
                )
            return
        self.settings.enabled = False
        try:
            if self.ee.service_running():
                self.ee.set_bypass(True)
        except BackendError as exc:
            # Bypass failed, so processing may still be active.  Put the UI
            # back into the honest ON state rather than claiming silence.
            self.settings.enabled = True
            self._toggle.set_value_silent(True)
            self._show_error(str(exc))
            self._update_enhancement_texts()
            self._update_backend_status()
            self._schedule_save()
            return
        self._clear_error()
        self._set_status("Enhancement off — unprocessed system audio")
        self._notify("Enhancement off", "Audio is now unprocessed.")
        self._update_enhancement_texts()
        self._update_backend_status()
        self._schedule_save()

    def _apply_enhancement_now(self) -> bool:
        if not self.settings.enabled:
            return False
        try:
            self.ee.apply_state(self.settings.state)
        except BackendError as exc:
            self.settings.enabled = False
            self._toggle.set_value_silent(False)
            self._show_error(str(exc))
            self._update_enhancement_texts()
            self._update_backend_status()
            self._schedule_save()
            return False
        self._clear_error()
        self._set_status(
            f"Enhancement on — {self._profile_label()} profile applied via EasyEffects")
        self._update_enhancement_texts()
        self._update_backend_status()
        self._schedule_save()
        return True

    # ------------------------------------------------------------- profiles
    def _on_profile_selected(self, name: str) -> None:
        if name == "Custom":
            source = self.settings.custom_state or self.settings.state
        else:
            source = BUILTIN_PROFILES[name].state
            self._last_builtin_profile = name
        self.settings.state = copy.deepcopy(source.sanitized())
        self.settings.profile = name
        self._active_preset = ""
        if name == "Custom":
            self.settings.custom_state = copy.deepcopy(self.settings.state)
        self._refresh_tone_sliders()
        self._refresh_eq_sliders()
        self._update_preset_dirty()
        self._refresh_profile_reset_state()
        if self.settings.enabled:
            self._apply_enhancement_now()
        else:
            self._set_status(f"{name} profile selected")
            self._update_enhancement_texts()
            self._schedule_save()

    def _on_tone_changed(self, kind: str, db: float) -> None:
        setattr(self.settings.state, kind, db)
        self._mark_custom()
        self._refresh_eq_sliders()
        self._schedule_apply()
        self._schedule_save()
        self._update_home_summary()
        self._update_effects_summary()

    def _on_eq_band_changed(self, index: int, effective_db: float) -> None:
        offsets = self.settings.state.tone_offsets()
        base = clamp_gain(effective_db - offsets[index])
        self.settings.state.eq[index] = base
        actual_effective = clamp_gain(base + offsets[index])
        if abs(actual_effective - effective_db) > 0.01:
            self._eq_bands[index].set_value(actual_effective)
        self._mark_custom()
        self._schedule_apply()
        self._schedule_save()
        self._update_home_summary()
        self._update_effects_summary()

    def _on_eq_preset(self, name: str) -> None:
        self.settings.state.eq = list(EQ_PRESETS[name])
        self._mark_custom()
        self._refresh_eq_sliders()
        self._set_status(f"EQ preset applied: {name}")
        self._schedule_apply()
        self._schedule_save()
        self._update_home_summary()
        self._update_effects_summary()

    def _on_reset_eq(self) -> None:
        state = self.settings.state
        state.eq = [0.0] * len(state.eq)
        state.bass = 0.0
        state.mid = 0.0
        state.treble = 0.0
        self._mark_custom()
        self._refresh_tone_sliders()
        self._refresh_eq_sliders()
        self._set_status("Equalizer and tone controls reset to flat")
        self._schedule_apply()
        self._schedule_save()
        self._update_home_summary()
        self._update_effects_summary()

    def _on_reset_all(self) -> None:
        if not self._confirm(
            "Reset all settings",
            "Restore the Music profile and 70% volume? User presets are kept.",
        ):
            return
        self.settings.state = BUILTIN_PROFILES["Music"].state.sanitized()
        self.settings.profile = "Music"
        self._last_builtin_profile = "Music"
        self._active_preset = ""
        self._profile_buttons["Music"].setChecked(True)
        self._refresh_tone_sliders()
        self._refresh_eq_sliders()
        self._update_preset_dirty()
        self._refresh_profile_reset_state()
        self.settings.volume_percent = 70
        self._volume_slider.setValue(70)
        self._volume_label.setText("70%")
        self._volume_timer.start()
        self._set_status("Settings reset to Music defaults")
        if self.settings.enabled:
            self._apply_enhancement_now()
        else:
            self._update_enhancement_texts()
        self._schedule_save()
        self._update_home_summary()
        self._update_effects_summary()

    # ------------------------------------------------------------- presets
    def _refresh_preset_list(self, select_name: str | None = None) -> None:
        if not hasattr(self, "_preset_list"):
            return
        current = select_name
        if current is None and self._preset_list.currentItem() is not None:
            current = self._preset_list.currentItem().data(Qt.ItemDataRole.UserRole)
        self._refreshing_presets = True
        try:
            self._preset_list.clear()
            names = sorted(
                self.settings.user_presets,
                key=lambda value: value.casefold(),
            )
            for name in names:
                item = QListWidgetItem(name)
                item.setData(Qt.ItemDataRole.UserRole, name)
                item.setToolTip(f"Apply preset “{name}”")
                self._preset_list.addItem(item)
            if current in self.settings.user_presets:
                matches = self._preset_list.findItems(
                    current, Qt.MatchFlag.MatchExactly)
                if matches:
                    self._preset_list.setCurrentItem(matches[0])
        finally:
            self._refreshing_presets = False
        self._preset_count.setText(f"{len(names)} saved")
        self._preset_empty.setVisible(not names)

    def _selected_preset_name(self) -> str:
        item = self._preset_list.currentItem()
        return str(item.data(Qt.ItemDataRole.UserRole)) if item else ""

    def _on_preset_selection_changed(self) -> None:
        if self._refreshing_presets:
            return
        name = self._selected_preset_name()
        if name:
            self._apply_preset(name)

    def _apply_preset(self, name: str) -> None:
        state = self.settings.user_presets.get(name)
        if state is None:
            return
        self.settings.state = copy.deepcopy(state.sanitized())
        self.settings.profile = "Custom"
        self.settings.custom_state = copy.deepcopy(self.settings.state)
        self._active_preset = name
        self._profile_buttons["Custom"].setChecked(True)
        self._refresh_tone_sliders()
        self._refresh_eq_sliders()
        self._update_preset_dirty()
        self._refresh_profile_reset_state()
        if self.settings.enabled:
            self._apply_enhancement_now()
        else:
            self._set_status(f"Preset applied: {name}")
            self._update_enhancement_texts()
            self._schedule_save()
        self._update_home_summary()
        self._update_effects_summary()

    def _reserved_preset_name(self, name: str) -> bool:
        return name in BUILTIN_PROFILES or name in ("Custom", "")

    def _unique_preset_name(self, base: str) -> str:
        clean = " ".join(base.split()).strip()[:64] or "Preset"
        if not self._reserved_preset_name(clean) and clean not in self.settings.user_presets:
            return clean
        counter = 2
        while True:
            suffix = " (imported)" if counter == 2 else f" ({counter})"
            candidate = f"{clean[: 64 - len(suffix)]}{suffix}"
            if candidate not in self.settings.user_presets:
                return candidate
            counter += 1

    def _ask_preset_name(self, title: str, default: str) -> str:
        name, accepted = QInputDialog.getText(
            self, title, "Preset name:", QLineEdit.EchoMode.Normal, default)
        if not accepted:
            return ""
        name = " ".join(name.split()).strip()[:64]
        if not name:
            QMessageBox.warning(self, title, "A preset name cannot be empty.")
            return ""
        if self._reserved_preset_name(name):
            QMessageBox.warning(
                self, title,
                "That name belongs to a built-in profile. Choose another name.")
            return ""
        return name

    def _save_current_preset(self) -> None:
        default = self._active_preset or "My preset"
        name = self._ask_preset_name("Save current preset", default)
        if not name:
            return
        if name in self.settings.user_presets and not self._confirm(
            "Overwrite preset",
            f"A preset named “{name}” already exists. Overwrite it?",
        ):
            return
        self.settings.user_presets[name] = copy.deepcopy(
            self.settings.state.sanitized())
        self._active_preset = name
        self._refresh_preset_list(name)
        self._update_preset_dirty()
        self._schedule_save()
        self._set_status(f"Preset saved: {name}")
        self._update_home_summary()

    def _rename_preset(self) -> None:
        old = self._selected_preset_name()
        if not old:
            QMessageBox.information(
                self, "Rename preset", "Select a user preset first.")
            return
        name = self._ask_preset_name("Rename preset", old)
        if not name or name == old:
            return
        if name in self.settings.user_presets:
            QMessageBox.warning(
                self, "Rename preset",
                f"A preset named “{name}” already exists.")
            return
        self.settings.user_presets[name] = self.settings.user_presets.pop(old)
        if self._active_preset == old:
            self._active_preset = name
        self._refresh_preset_list(name)
        self._update_preset_dirty()
        self._schedule_save()
        self._set_status(f"Preset renamed to {name}")
        self._update_home_summary()

    def _duplicate_preset(self) -> None:
        old = self._selected_preset_name()
        if not old:
            QMessageBox.information(
                self, "Duplicate preset", "Select a user preset first.")
            return
        name = self._unique_preset_name(f"{old} copy")
        self.settings.user_presets[name] = copy.deepcopy(
            self.settings.user_presets[old])
        self._refresh_preset_list(name)
        self._schedule_save()
        self._set_status(f"Preset duplicated: {name}")

    def _delete_preset(self) -> None:
        name = self._selected_preset_name()
        if not name:
            QMessageBox.information(
                self, "Delete preset", "Select a user preset first.")
            return
        if not self._confirm(
            "Delete preset", f"Delete the user preset “{name}”? This cannot be undone."):
            return
        self.settings.user_presets.pop(name, None)
        if self._active_preset == name:
            self._active_preset = ""
        self._refresh_preset_list()
        self._update_preset_dirty()
        self._schedule_save()
        self._set_status(f"Preset deleted: {name}")
        self._update_home_summary()

    def _import_preset(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Import Sonance preset",
            str(Path.home()),
            PRESET_FILTER,
            options=QFileDialog.Option.DontUseNativeDialog,
        )
        if not path:
            return
        try:
            name, state = read_preset_file(path)
        except PresetError as exc:
            QMessageBox.warning(self, "Import preset", str(exc))
            return
        final_name = self._unique_preset_name(name)
        self.settings.user_presets[final_name] = state
        self._refresh_preset_list(final_name)
        self._schedule_save()
        self._set_status(f"Preset imported: {final_name}")
        if final_name != name:
            QMessageBox.information(
                self, "Preset imported",
                f"“{name}” was imported as “{final_name}” to avoid overwriting "
                "an existing preset.")

    def _export_selected_preset(self) -> None:
        name = self._selected_preset_name()
        if not name:
            QMessageBox.information(
                self, "Export preset", "Select a user preset first.")
            return
        self._export_preset(name, self.settings.user_presets[name])

    def _export_current_preset(self) -> None:
        name = self._active_preset or "Current settings"
        self._export_preset(name, self.settings.state)

    def _export_preset(self, name: str, state) -> None:
        suggested = f"{name.replace('/', '-')}.sonance.json"
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Export Sonance preset",
            str(Path.home() / suggested),
            PRESET_FILTER,
            options=QFileDialog.Option.DontUseNativeDialog,
        )
        if not path:
            return
        try:
            write_preset_file(path, name, state)
        except PresetError as exc:
            QMessageBox.warning(self, "Export preset", str(exc))
            return
        self._set_status(f"Preset exported: {Path(path).name}")

    # -------------------------------------------------------------- devices
    def _populate_devices(self, *, repopulate: bool = False) -> None:
        try:
            sinks = self.pw.list_sinks()
        except BackendError as exc:
            self._device_combo.clear()
            self._device_combo.addItem("PipeWire unavailable", "")
            self._device_combo.setEnabled(False)
            self._volume_slider.setEnabled(False)
            self._mute_button.setEnabled(False)
            self._device_detail.setText(str(exc))
            self._current_sink = ""
            self._device_names = []
            self._set_state(self._status_dot, "error")
            self._backend_status.setText("PipeWire unreachable")
            self._update_home_summary()
            return

        self._device_combo.setEnabled(True)
        self._volume_slider.setEnabled(True)
        self._mute_button.setEnabled(True)
        self._device_names = [s.name for s in sinks]

        previous = self._current_sink or self.settings.device_name
        self._device_combo.blockSignals(True)
        self._device_combo.clear()
        chosen_index = -1
        default_index = -1
        used_labels: set[str] = set()
        for idx, sink in enumerate(sinks):
            label = sink.short_label
            if label in used_labels:
                suffix = 2
                candidate = f"{label} ({suffix})"
                while candidate in used_labels:
                    suffix += 1
                    candidate = f"{label} ({suffix})"
                label = candidate
            used_labels.add(label)
            self._device_combo.addItem(label, sink.name)
            self._device_combo.setItemData(
                idx, sink.description, Qt.ItemDataRole.ToolTipRole)
            if sink.is_default:
                default_index = idx
            if previous and sink.name == previous:
                chosen_index = idx
        if chosen_index < 0:
            chosen_index = default_index if default_index >= 0 else 0
        if sinks:
            self._device_combo.setCurrentIndex(chosen_index)
            self._current_sink = sinks[chosen_index].name
            self._device_detail.setText(sinks[chosen_index].description)
        else:
            self._current_sink = ""
            self._device_detail.setText("No audio output devices found.")
        self._device_combo.blockSignals(False)
        self._refresh_volume_from_sink()
        self._update_home_summary()
        if repopulate:
            self._set_status("Output devices refreshed")

    def _on_device_changed(self, _index: int) -> None:
        name = self._device_combo.currentData()
        if not name or name == self._current_sink:
            return
        previous_sink = self._current_sink
        previous_index = self._device_combo.findData(previous_sink)
        try:
            if self.settings.enabled or self.ee.service_running():
                self.ee.set_output_device(name)
                if self.settings.enabled:
                    self.ee.apply_state(self.settings.state)
                elif self.ee.service_running():
                    self.ee.set_bypass(True)
            else:
                self.pw.set_default_sink(name)
        except BackendError as exc:
            self._show_error(str(exc))
            if previous_index >= 0:
                self._device_combo.blockSignals(True)
                self._device_combo.setCurrentIndex(previous_index)
                self._device_combo.blockSignals(False)
            return
        self._current_sink = name
        self.settings.device_name = name
        for idx in range(self._device_combo.count()):
            if self._device_combo.itemData(idx) == name:
                self._device_detail.setText(
                    str(self._device_combo.itemData(
                        idx, Qt.ItemDataRole.ToolTipRole) or name))
                break
        self._clear_error()
        self._set_status(f"Output device: {self._device_combo.currentText()}")
        self._refresh_volume_from_sink()
        self._update_enhancement_texts()
        self._update_backend_status()
        self._update_home_summary()
        self._schedule_save()

    # --------------------------------------------------------------- volume
    def _on_volume_changed(self, value: int) -> None:
        self._volume_label.setText(f"{value}%")
        self.settings.volume_percent = value
        self._volume_timer.start()
        self._schedule_save()

    def _apply_volume(self) -> None:
        if not self._current_sink:
            return
        try:
            self.pw.set_volume_percent(
                self._current_sink, self._volume_slider.value())
        except BackendError as exc:
            self._show_error(str(exc))

    def _refresh_volume_from_sink(self) -> None:
        if not self._current_sink:
            return
        try:
            percent = self.pw.get_volume_percent(self._current_sink)
            muted = self.pw.get_muted(self._current_sink)
        except BackendError:
            percent = self.settings.volume_percent
            muted = False
        self.settings.volume_percent = percent
        self._volume_slider.blockSignals(True)
        self._volume_slider.setValue(percent)
        self._volume_slider.blockSignals(False)
        self._volume_label.setText(f"{percent}%")
        self._mute_button.blockSignals(True)
        self._mute_button.setChecked(muted)
        self._mute_button.blockSignals(False)
        self._mute_button.setText("Unmute" if muted else "Mute")

    def _on_mute_toggled(self, muted: bool) -> None:
        if not self._current_sink:
            return
        try:
            self.pw.set_muted(self._current_sink, muted)
            self._mute_button.setText("Unmute" if muted else "Mute")
            self._set_status("Output muted" if muted else "Output unmuted")
        except BackendError as exc:
            self._mute_button.blockSignals(True)
            self._mute_button.setChecked(not muted)
            self._mute_button.blockSignals(False)
            self._show_error(str(exc))

    # ----------------------------------------------------------------- poll
    def _poll(self) -> None:
        try:
            names = [s.name for s in self.pw.list_sinks()]
        except BackendError:
            if self._device_names:
                self._populate_devices()
            return
        if names != self._device_names:
            self._populate_devices()
            return
        if self._current_sink and not self._volume_slider.isSliderDown():
            self._refresh_volume_from_sink()

    # ------------------------------------------------------------- refresh
    def _refresh_controls_from_settings(self) -> None:
        resume_changed = False
        if self.settings.enabled and not self.settings.resume_enhancement:
            # The user asked Sonance not to resume processing on launch.
            self.settings.enabled = False
            resume_changed = True
        profile = self.settings.profile
        if profile in self._profile_buttons:
            self._profile_buttons[profile].setChecked(True)
        self._toggle.set_value_silent(self.settings.enabled)
        self._confirm_toggle.set_value_silent(self.settings.confirm_destructive)
        self._resume_toggle.set_value_silent(self.settings.resume_enhancement)
        self._notifications_toggle.set_value_silent(self.settings.notifications)
        self._refresh_tone_sliders()
        self._refresh_eq_sliders()
        self._volume_slider.setValue(self.settings.volume_percent)
        self._volume_label.setText(f"{self.settings.volume_percent}%")
        self._refresh_profile_reset_state()
        if resume_changed:
            self._schedule_save()

    def _refresh_tone_sliders(self) -> None:
        state = self.settings.state
        self._tone_sliders["bass"].set_value(state.bass)
        self._tone_sliders["mid"].set_value(state.mid)
        self._tone_sliders["treble"].set_value(state.treble)

    def _refresh_eq_sliders(self) -> None:
        effective = self.settings.state.effective_eq()
        for band, gain in zip(self._eq_bands, effective):
            band.set_value(gain)

    # ---------------------------------------------------------------- close
    def closeEvent(self, event) -> None:  # noqa: N802
        self._poll_timer.stop()
        self._save_settings()
        # EasyEffects is intentionally left running: enhancement state is
        # represented by its bypass flag, and quitting it here would
        # abruptly reroute every application stream back to the hardware.
        super().closeEvent(event)
