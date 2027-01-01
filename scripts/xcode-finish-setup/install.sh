#!/bin/bash
# Install or update the xcode-finish-setup LaunchDaemon (macOS). Run: sudo bash install.sh
# Remove: sudo bash install.sh --remove
set -eu
[ "$(id -u)" -eq 0 ] || { echo "run with sudo"; exit 1; }
L=com.elikesbikes.xcode-finish-setup; D=/usr/local/lib/xcode-finish-setup; P=/Library/LaunchDaemons/$L.plist
launchctl bootout "system/$L" 2>/dev/null || true
if [ "${1:-}" = --remove ]; then rm -rf "$D" "$P" /var/db/xcode-finish-setup; echo "removed"; exit 0; fi
S=$(cd "$(dirname "$0")" && pwd)
# root-owned copies: a root job must not run a file that a normal user can change
install -d -o root -g wheel -m 755 "$D"
install -o root -g wheel -m 755 "$S/xcode-finish-setup.sh" "$D/"
install -o root -g wheel -m 644 "$S/$L.plist" "$P"
plutil -lint "$P" >/dev/null
for _ in 1 2 3 4 5; do launchctl bootstrap system "$P" 2>/dev/null && break; sleep 1; done
launchctl print "system/$L" >/dev/null && echo "INSTALLED: $L"
bash "$D/xcode-finish-setup.sh" --check
