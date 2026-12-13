#!/usr/bin/env bash
#
# uninstall.sh — Remove the user-local Sonance installation.
#
# Removes:
#   ~/.local/bin/sonance
#   ~/.local/share/sonance/          (application files)
#   ~/.local/share/applications/sonance.desktop
#   ~/.local/share/icons/hicolor/scalable/apps/sonance.svg
#
# Preserves:
#   ~/.config/aegis-audio/           (user settings and presets)
#   ~/.local/share/easyeffects/      (EasyEffects configuration)
#
# Safe to run more than once.  No root required.
#
set -euo pipefail

APP_NAME="sonance"
BIN_DIR="$HOME/.local/bin"
APP_DIR="$HOME/.local/share/$APP_NAME"
DESKTOP_FILE="$HOME/.local/share/applications/$APP_NAME.desktop"
ICON_FILE="$HOME/.local/share/icons/hicolor/scalable/apps/$APP_NAME.svg"

log()  { printf '%s\n' "$*"; }
warn() { printf '\033[1;33mwarn:\033[0m %s\n' "$*" >&2; }

removed_any=0

remove_file() {
    local path="$1"
    if [[ -e "$path" || -L "$path" ]]; then
        rm -rf "$path"
        log "removed: $path"
        removed_any=1
    fi
}

main() {
    log "=== Sonance Uninstaller (user-local) ==="
    log ""

    remove_file "$BIN_DIR/$APP_NAME"
    remove_file "$APP_DIR"
    remove_file "$DESKTOP_FILE"
    remove_file "$ICON_FILE"

    # Refresh desktop database and icon cache.
    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
    fi
    if command -v xdg-desktop-menu >/dev/null 2>&1; then
        xdg-desktop-menu forceupdate 2>/dev/null || true
    fi
    if command -v gtk-update-icon-cache >/dev/null 2>&1; then
        gtk-update-icon-cache -qt "$HOME/.local/share/icons/hicolor" 2>/dev/null || true
    fi

    log ""
    if [[ $removed_any -eq 1 ]]; then
        log "=== Uninstallation complete ==="
    else
        log "=== Sonance was not installed (nothing to remove) ==="
    fi
    log ""
    log "User settings and presets were preserved under:"
    log "  ~/.config/aegis-audio/"
    log ""
    log "To reinstall, run: ./install.sh"
}

main "$@"
