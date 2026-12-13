#!/usr/bin/env bash
# Build a Sonance AppImage using linuxdeploy + linuxdeploy-plugin-qt.
#
# Prerequisites (not installed in this environment):
#   appimagetool, linuxdeploy, linuxdeploy-plugin-qt
#
# Status: build script provided. AppImage not yet built or published.
#
set -euo pipefail

APP=sonance
VERSION="${VERSION:-0.3.0}"
APPDIR="$(pwd)/packaging/appimage/AppDir"
OUT="$(pwd)/packaging/appimage/out"
TOOL_DIR="$(pwd)/packaging/appimage/tools"

mkdir -p "$APPDIR" "$OUT" "$TOOL_DIR"

# --- download tools if missing -----------------------------------------------
if [[ ! -x "$TOOL_DIR/linuxdeploy" ]]; then
  echo "Downloading linuxdeploy..."
  curl -Lo "$TOOL_DIR/linuxdeploy" \
    "https://github.com/linuxdeploy/linuxdeploy/releases/download/continuous/linuxdeploy-x86_64.AppImage"
  chmod +x "$TOOL_DIR/linuxdeploy"
fi
if [[ ! -x "$TOOL_DIR/linuxdeploy-plugin-qt" ]]; then
  echo "Downloading linuxdeploy-plugin-qt..."
  curl -Lo "$TOOL_DIR/linuxdeploy-plugin-qt" \
    "https://github.com/linuxdeploy/linuxdeploy-plugin-qt/releases/download/continuous/linuxdeploy-plugin-qt-x86_64.AppImage"
  chmod +x "$TOOL_DIR/linuxdeploy-plugin-qt"
fi
if [[ ! -x "$TOOL_DIR/appimagetool" ]]; then
  echo "Downloading appimagetool..."
  curl -Lo "$TOOL_DIR/appimagetool" \
    "https://github.com/AppImage/AppImageKit/releases/download/continuous/appimagetool-x86_64.AppImage"
  chmod +x "$TOOL_DIR/appimagetool"
fi

# --- clean AppDir ------------------------------------------------------------
rm -rf "$APPDIR"
mkdir -p "$APPDIR/usr/lib/sonance" \
         "$APPDIR/usr/bin" \
         "$APPDIR/usr/share/applications" \
         "$APPDIR/usr/share/icons/hicolor/scalable/apps"

# --- copy application --------------------------------------------------------
cp main.py audio core ui profiles assets "$APPDIR/usr/lib/sonance/"
g++ -O2 -o "$APPDIR/usr/lib/sonance/launcher/sonance" launcher/sonance.cpp \
    $(python3-config --includes) \
    $(python3-config --ldflags --embed)

# symlink on PATH -> launcher (launcher resolves main.py relative to itself)
ln -sf /usr/lib/sonance/launcher/sonance "$APPDIR/usr/bin/sonance"

cp sonance.desktop "$APPDIR/usr/share/applications/sonance.desktop"
sed -i 's|^Exec=sonance.*|Exec=sonance|' "$APPDIR/usr/share/applications/sonance.desktop"
cp assets/sonance.svg "$APPDIR/usr/share/icons/hicolor/scalable/apps/sonance.svg"

# --- AppRun ------------------------------------------------------------------
cat > "$APPDIR/AppRun" <<'EOF'
#!/usr/bin/env bash
SELF_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PYTHONPATH="$SELF_DIR/usr/lib/sonance${PYTHONPATH:+:$PYTHONPATH}"
export SONANCE_APP_DIR="$SELF_DIR/usr/lib/sonance"
exec "$SELF_DIR/usr/bin/sonance" "$@"
EOF
chmod +x "$APPDIR/AppRun"

# --- desktop integration -----------------------------------------------------
cd "$APPDIR"
"$TOOL_DIR/linuxdeploy" \
  --appdir "$APPDIR" \
  --desktop-file "$APPDIR/usr/share/applications/sonance.desktop" \
  --icon-file "$APPDIR/usr/share/icons/hicolor/scalable/apps/sonance.svg" \
  --export-desktop \
  || true
"$TOOL_DIR/linuxdeploy-plugin-qt" \
  --appdir "$APPDIR" \
  || true

# --- package AppImage --------------------------------------------------------
"$TOOL_DIR/appimagetool" "$APPDIR" "$OUT/sonance-${VERSION}-x86_64.AppImage"

echo "AppImage: $OUT/sonance-${VERSION}-x86_64.AppImage"
