#!/bin/sh
# Installs BroHub for the current user. No root needed. Undo with: ./install.sh --uninstall
set -eu
here=$(cd "$(dirname "$0")" && pwd)
bin="$HOME/.local/bin"
share="${XDG_DATA_HOME:-$HOME/.local/share}"
entry="$share/applications/brohub.desktop"
icon="$share/icons/hicolor/512x512/apps/brohub.png"

if [ "${1:-}" = "--uninstall" ]; then
    rm -f "$bin/brohub" "$entry" "$icon"
    echo "BroHub removed. Your nodes, their data and your settings were kept."
    exit 0
fi

mkdir -p "$bin" "$(dirname "$entry")" "$(dirname "$icon")"
install -m 755 "$here/BroHub" "$bin/brohub"
install -m 644 "$here/icon.png" "$icon"
cat > "$entry" <<EOF
[Desktop Entry]
Type=Application
Name=BroHub
Comment=Run a Holo Edge Node or Wind Tunnel runner
Exec="$bin/brohub"
Icon=$icon
Terminal=false
Categories=Network;Utility;
EOF
echo "BroHub installed. Open it from your applications menu, or run: $bin/brohub"
