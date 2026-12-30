#!/usr/bin/env bash
# Installs the finished package the way a user would, opens the app, then uninstalls. Meant for CI.
set -euo pipefail
cd "$(dirname "$0")/.."
export BROHUB_HOME="${RUNNER_TEMP:-/tmp}/brohub-test"
case "$(uname -s)" in
  Linux)
    tmp=$(mktemp -d); tar -C "$tmp" -xzf dist/BroHub-linux-x64.tar.gz
    "$tmp/BroHub-linux/install.sh"
    grep -q "Exec=\"$HOME/.local/bin/brohub\"" "$HOME/.local/share/applications/brohub.desktop"
    xvfb-run -a "$HOME/.local/bin/brohub" --self-test
    "$tmp/BroHub-linux/install.sh" --uninstall
    test ! -e "$HOME/.local/bin/brohub"
    ;;
  Darwin)
    hdiutil attach -nobrowse -mountpoint /tmp/brohub-dmg dist/BroHub-macos-*.dmg
    cp -R /tmp/brohub-dmg/BroHub.app /Applications/
    hdiutil detach /tmp/brohub-dmg
    codesign --verify --deep /Applications/BroHub.app
    /Applications/BroHub.app/Contents/MacOS/BroHub --self-test
    rm -rf /Applications/BroHub.app
    ;;
  *)
    export MSYS_NO_PATHCONV=1
    app="$(cygpath "$LOCALAPPDATA")/Programs/BroHub"
    dist/BroHub-windows-setup.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART
    test -f "$(cygpath "$APPDATA")/Microsoft/Windows/Start Menu/Programs/BroHub.lnk"
    "$app/BroHub.exe" --self-test
    "$app/unins000.exe" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART
    for _ in $(seq 20); do [ -e "$app/BroHub.exe" ] || break; sleep 1; done
    test ! -e "$app/BroHub.exe"
    ;;
esac
echo "Install, open and uninstall all worked."
