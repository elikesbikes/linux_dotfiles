#!/usr/bin/env bash
# Installs reviere-data-guard where a Claude session can't edit it: root-owned files under /etc/claude-code,
# registered through Claude Code's managed settings (they apply to every project and can't be switched off from
# a user's settings). Run by the owner:   sudo ./install.sh          remove:   sudo ./install.sh --uninstall
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ETC=/etc/claude-code
HOOK="$ETC/hooks/reviere-data-guard.py"
DROPIN="$ETC/managed-settings.d/50-reviere-data-guard.json"

if [ "$(id -u)" -ne 0 ]; then
    echo "ERROR: run with sudo (the files must belong to root)." >&2
    exit 1
fi

if [ "${1:-}" = "--uninstall" ]; then
    rm -f "$HOOK" "$DROPIN"
    echo "SUCCESS: reviere-data-guard removed. Sessions started from now on have no guard."
    exit 0
fi

command -v python3 >/dev/null || { echo "ERROR: python3 is needed." >&2; exit 1; }
[ -x /usr/bin/python3 ] || { echo "ERROR: /usr/bin/python3 is needed (the hook is registered with that path)." >&2; exit 1; }

echo "--> Running the guard's tests"
python3 -W error "$HERE/test_reviere_data_guard.py" >/dev/null 2>&1 || { echo "ERROR: the tests fail; nothing installed." >&2; exit 1; }
# A managed settings file that isn't valid JSON stops Claude Code from starting, so check before it goes in.
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); assert isinstance(d, dict) and "hooks" in d' "$HERE/50-reviere-data-guard.json" \
    || { echo "ERROR: the settings file is not valid; nothing installed." >&2; exit 1; }

echo "--> Installing to $ETC"
install -d -o root -g root -m 755 "$ETC" "$ETC/hooks" "$ETC/managed-settings.d"
install -o root -g root -m 755 "$HERE/reviere-data-guard.py" "$HOOK"
install -o root -g root -m 644 "$HERE/50-reviere-data-guard.json" "$DROPIN"

echo "--> Checking the installed hook"
OUT=$(printf '%s' '{"tool_name":"Read","tool_input":{"file_path":"/home/x/devops/projects/reviere/data/storage.json"},"permission_mode":"default","session_id":"install-check"}' | /usr/bin/python3 "$HOOK")
echo "$OUT" | grep -q '"permissionDecision": "ask"' || { echo "ERROR: the installed hook did not ask; check $HOOK" >&2; exit 1; }

echo "SUCCESS: reviere-data-guard $(grep -m1 -oE "VERSION = '[0-9.]+'" "$HOOK" | grep -oE '[0-9.]+') installed."
echo "         It applies to Claude sessions started from now on (running sessions keep their old hooks)."
