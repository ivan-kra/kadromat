#!/bin/bash
# Builds dist/Кадромат.app and dist/Kadromat-mac-<arch>.zip on macOS.
# Needs Python 3.12 with the packages from requirements.txt (pip install -r requirements.txt).
set -euo pipefail
cd "$(dirname "$0")"
APP="Кадромат"
PY="${PYTHON:-python3}"
VERSION=$("$PY" -c "import sys; sys.path.insert(0, 'src'); from kadromat import __version__; print(__version__)")
ARCH=$(uname -m)

"$PY" tools/make_icon.py
"$PY" -m PyInstaller --noconfirm --clean --windowed \
  --name "$APP" \
  --icon resources/icon.icns \
  --osx-bundle-identifier bg.libplovdiv.kadromat \
  --add-data "resources:resources" \
  --paths src \
  --exclude-module tkinter \
  --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.QtWebEngineWidgets \
  --exclude-module PySide6.QtQml --exclude-module PySide6.QtQuick --exclude-module PySide6.QtPdf \
  --exclude-module PySide6.QtMultimedia --exclude-module PySide6.Qt3DCore \
  --exclude-module PySide6.QtNetwork --exclude-module PySide6.QtCharts \
  --distpath dist --workpath build \
  src/Kadromat.py

PLIST="dist/$APP.app/Contents/Info.plist"
plutil -replace CFBundleShortVersionString -string "$VERSION" "$PLIST"
plutil -replace CFBundleVersion -string "$VERSION" "$PLIST"
plutil -replace NSHumanReadableCopyright -string "Copyright © 2026 Иван Крачанов. Лиценз MIT." "$PLIST"
plutil -replace NSHighResolutionCapable -bool true "$PLIST"
# Info.plist changed, so re-sign (ad hoc; no Apple Developer certificate)
codesign --force --deep --sign - "dist/$APP.app"

# zip: a folder with the app, README and LICENSE (ditto keeps the bundle's links and signature intact)
STAGE="dist/mac/$APP"
rm -rf dist/mac && mkdir -p "$STAGE"
ditto "dist/$APP.app" "$STAGE/$APP.app"
cp README.md LICENSE "$STAGE/"
ZIP="dist/Kadromat-$VERSION-mac-$ARCH.zip"
rm -f "$ZIP"
ditto -c -k --sequesterRsrc --keepParent "$STAGE" "$ZIP"
echo "Done: $ZIP"
