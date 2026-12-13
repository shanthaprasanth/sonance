"""Compatibility accessors for the Sonance theme system.

The palette itself lives in :mod:`ui.theme` so it can be swapped live.  This
module keeps the historical import location working for any external script
while exposing the generated stylesheet for the active theme.
"""

from __future__ import annotations

from ui.theme import (
    DARK,
    LIGHT,
    THEME_LABELS,
    THEME_MODES,
    ThemeManager,
    ThemeTokens,
    build_qss,
    current_tokens,
    set_current_tokens,
    tokens_for,
)

# Kept for code that imported the old constant.  New code should call
# ``build_qss(current_tokens())`` or let ThemeManager apply the stylesheet.
APP_QSS = build_qss(DARK)

__all__ = [
    "APP_QSS",
    "DARK",
    "LIGHT",
    "THEME_LABELS",
    "THEME_MODES",
    "ThemeManager",
    "ThemeTokens",
    "build_qss",
    "current_tokens",
    "set_current_tokens",
    "tokens_for",
]
