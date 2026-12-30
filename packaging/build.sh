#!/usr/bin/env bash
# Builds the app and its installer for the system this runs on, into dist/.
set -euo pipefail
cd "$(dirname "$0")/.."
version=$(python -c "import brohub; print(brohub.__version__)")
sep=:; mode=--onefile
case "$(uname -s)" in
  Darwin) mode=--onedir ;;
  MINGW*|MSYS*) sep=';' ;;
esac
python -m PyInstaller --noconfirm --clean --windowed $mode --name BroHub \
  --icon assets/icon.png --add-data "assets/icon.png${sep}assets" main.py

case "$(uname -s)" in
  Linux)
    rm -rf dist/BroHub-linux && mkdir dist/BroHub-linux
    cp dist/BroHub assets/icon.png dist/BroHub-linux/
    install -m 755 packaging/install.sh dist/BroHub-linux/install.sh
    tar -C dist -czf dist/BroHub-linux-x64.tar.gz BroHub-linux
    ;;
  Darwin)
    arch=$([ "$(uname -m)" = arm64 ] && echo apple-silicon || echo intel)
    rm -rf dist/dmg && mkdir dist/dmg
    cp -R dist/BroHub.app dist/dmg/
    ln -s /Applications dist/dmg/Applications
    hdiutil create -volname BroHub -srcfolder dist/dmg -ov -format UDZO "dist/BroHub-macos-$arch.dmg"
    ;;
  *)
    iscc=$(command -v iscc || echo "/c/Program Files (x86)/Inno Setup 6/ISCC.exe")
    MSYS_NO_PATHCONV=1 "$iscc" /Qp "/DAppVersion=$version" packaging/windows.iss
    ;;
esac
