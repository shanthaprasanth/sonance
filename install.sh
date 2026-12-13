#!/usr/bin/env bash
#
# install.sh — Install Sonance for the current user (no root required).
#
# Installs:
#   ~/.local/share/sonance/      — application files (Python + assets)
#   ~/.local/share/sonance/launcher/sonance  — native C++ launcher
#   ~/.local/bin/sonance         — symlink to the launcher (on PATH)
#   ~/.local/share/applications/sonance.desktop  — desktop menu entry
#   ~/.local/share/icons/hicolor/scalable/apps/sonance.svg  — app icon
#
# Safe to run more than once.  User settings and presets under
# ~/.config/aegis-audio/ are never touched.
#
set -euo pipefail

APP_NAME="sonance"
APP_DIR="$HOME/.local/share/$APP_NAME"
BIN_DIR="$HOME/.local/bin"
DESKTOP_DIR="$HOME/.local/share/applications"
ICON_DIR="$HOME/.local/share/icons/hicolor/scalable/apps"

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
log()  { printf '%s\n' "$*"; }
warn() { printf '\033[1;33mwarn:\033[0m %s\n' "$*" >&2; }
err()  { printf '\033[1;31merror:\033[0m %s\n' "$*" >&2; exit 1; }

have() { command -v "$1" >/dev/null 2>&1; }

# ---------------------------------------------------------------------------
# Dependency checks
# ---------------------------------------------------------------------------
check_dependencies() {
    local missing=0

    if ! have python3; then
        err "python3 is not installed. Install it from your distribution's package manager."
    fi

    if ! python3 -c "import PySide6" 2>/dev/null; then
        err "PySide6 is not available. Install it (e.g. \`sudo pacman -S python-pyside6\`)."
    fi

    if ! have pactl; then
        warn "pactl not found. Output device and volume control will not work."
        missing=1
    fi

    if ! have easyeffects; then
        warn "easyeffects not found. Equalizer and effects processing will not work."
        warn "Install it (e.g. \`sudo pacman -S easyeffects lsp-plugins calf\`)."
        missing=1
    fi

    if ! have g++; then
        warn "g++ not found. The native launcher cannot be rebuilt; a Python wrapper will be used instead."
    fi

    return $missing
}

# ---------------------------------------------------------------------------
# Build the native launcher (if g++ is available)
# ---------------------------------------------------------------------------
build_launcher() {
    if ! have g++; then
        return 0
    fi

    local src="$REPO_ROOT/launcher/sonance.cpp"
    local out="$APP_DIR/launcher/sonance"

    if [[ ! -f "$src" ]]; then
        err "launcher/sonance.cpp not found in $REPO_ROOT"
    fi

    mkdir -p "$APP_DIR/launcher"

    # Rebuild only if source is newer than binary, or binary is missing.
    if [[ ! -x "$out" || "$src" -nt "$out" ]]; then
        log "Building native launcher..."
        g++ -O2 -o "$out" "$src" \
            $(python3-config --includes) \
            $(python3-config --ldflags --embed) \
            || err "Failed to compile the native launcher."
    fi

    chmod 755 "$out"
}

# ---------------------------------------------------------------------------
# Install application files
# ---------------------------------------------------------------------------
install_files() {
    log "Installing application files to $APP_DIR ..."

    mkdir -p "$APP_DIR"

    cp "$REPO_ROOT/main.py" "$APP_DIR/main.py"
    cp -r "$REPO_ROOT/audio" "$APP_DIR/audio"
    cp -r "$REPO_ROOT/core" "$APP_DIR/core"
    cp -r "$REPO_ROOT/ui" "$APP_DIR/ui"
    cp -r "$REPO_ROOT/profiles" "$APP_DIR/profiles"
    cp -r "$REPO_ROOT/assets" "$APP_DIR/assets"

    # Remove __pycache__ directories from the installed copy.
    find "$APP_DIR" -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
}

# ---------------------------------------------------------------------------
# Install the terminal command
# ---------------------------------------------------------------------------
install_command() {
    log "Installing terminal command to $BIN_DIR/$APP_NAME ..."

    mkdir -p "$BIN_DIR"

    # Use a symlink (same pattern as claude/codex in ~/.local/bin).
    # /proc/self/exe resolves through the symlink, so the native launcher
    # finds its app directory correctly.
    ln -sfn "$APP_DIR/launcher/sonance" "$BIN_DIR/$APP_NAME"

    # Fallback wrapper if the launcher binary is missing (e.g. no g++).
    if [[ ! -x "$APP_DIR/launcher/sonance" ]]; then
        cat > "$BIN_DIR/$APP_NAME" <<EOF
#!/usr/bin/env bash
exec python3 "$APP_DIR/main.py" "\$@"
EOF
        chmod 755 "$BIN_DIR/$APP_NAME"
    fi
}

# ---------------------------------------------------------------------------
# Install the desktop entry
# ---------------------------------------------------------------------------
install_desktop() {
    log "Installing desktop entry to $DESKTOP_DIR/$APP_NAME.desktop ..."

    mkdir -p "$DESKTOP_DIR"

    cat > "$DESKTOP_DIR/$APP_NAME.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Sonance
GenericName=Audio Enhancement
Comment=Independent PipeWire audio enhancement
Exec=$APP_NAME
Icon=$APP_NAME
Terminal=false
StartupNotify=true
StartupWMClass=sonance
Categories=AudioVideo;Audio;
Keywords=audio;equalizer;pipewire;easyeffects;sonance;
EOF

    # Refresh the desktop database if the tool is available.
    if have update-desktop-database; then
        update-desktop-database "$DESKTOP_DIR" 2>/dev/null || true
    fi
    if have xdg-desktop-menu; then
        xdg-desktop-menu forceupdate 2>/dev/null || true
    fi
}

# ---------------------------------------------------------------------------
# Install the application icon
# ---------------------------------------------------------------------------
install_icon() {
    log "Installing icon to $ICON_DIR/$APP_NAME.svg ..."

    mkdir -p "$ICON_DIR"
    cp "$REPO_ROOT/assets/sonance.svg" "$ICON_DIR/$APP_NAME.svg"

    if have xdg-icon-resource; then
        xdg-icon-resource install --context apps --size scalable \
            "$REPO_ROOT/assets/sonance.svg" "$APP_NAME" 2>/dev/null || true
    fi
    if have gtk-update-icon-cache; then
        gtk-update-icon-cache -qt "$HOME/.local/share/icons/hicolor" 2>/dev/null || true
    fi
}

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
main() {
    log "=== Sonance Installer (user-local, no root required) ==="
    log ""

    check_dependencies || true

    install_files
    build_launcher
    install_command
    install_desktop
    install_icon

    log ""
    log "=== Installation complete ==="
    log ""
    log "Terminal:  sonance"
    log "Menu:      Look for 'Sonance' in your application launcher"
    log "Uninstall: $REPO_ROOT/uninstall.sh"
    log ""
    log "If 'sonance' is not found in a new terminal, open a new shell or add"
    log "  export PATH=\"\$HOME/.local/bin:\$PATH\""
    log "to your ~/.bashrc or ~/.zshrc."
    log ""
    log "Dependencies: PySide6, easyeffects, lsp-plugins, calf, pipewire, wireplumber."
    log "See README.md for full details."
}

main "$@"
