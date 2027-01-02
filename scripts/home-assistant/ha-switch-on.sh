#!/usr/bin/env bash
# Turn on one Home Assistant switch and show a desktop notice. Made for a keyboard shortcut.
#   ha-switch-on.sh <switch entity> [label]
#   ha-switch-on.sh switch.kasa_office_sempra_montors "Sempra monitor"
# The Home Assistant token comes from Proton Pass at run time (pp_load, this computer's own token); nothing is stored
# on disk. Only entities that start with "switch." are accepted. Every use is written to syslog (tag ha-switch-on).
# v1.0.0
set -uo pipefail

ENTITY="${1:-}"
LABEL="${2:-$ENTITY}"
HA_URL="${HA_URL:-https://ha.home.elikesbikes.com}"

say() { command -v notify-send >/dev/null 2>&1 && notify-send -a "Home Assistant" "$1" "${2:-}" || true; echo "$1 ${2:-}"; }
fail() { logger -t ha-switch-on -- "entity=$ENTITY result=FAILED reason=$1"; say "$LABEL: not turned on" "$1"; exit 1; }

case "$ENTITY" in
  switch.*[!a-z0-9_]*|switch.) fail "not a valid switch name" ;;
  switch.*) ;;
  *) echo "usage: ha-switch-on.sh <switch entity> [label]" >&2; exit 2 ;;
esac

# shellcheck disable=SC1091
source "$HOME/scripts/proton-pass/pass-secrets.sh" || fail "Proton Pass helper missing"
pp_load ha-switch-on "Keyboard shortcut: turn on $ENTITY" "HASS_TOKEN|homeassistant - HASS_TOKEN|note" >/dev/null 2>&1
[ -n "${HASS_TOKEN:-}" ] || fail "no Home Assistant token from Proton Pass"

# The token goes to curl on stdin (a config line), never on the command line.
CODE="$(printf 'header = "Authorization: Bearer %s"\n' "$HASS_TOKEN" | curl -sS -m 10 -o /dev/null -w '%{http_code}' -K - \
  -H 'Content-Type: application/json' -d "{\"entity_id\":\"$ENTITY\"}" "$HA_URL/api/services/switch/turn_on" 2>/dev/null)"
[ "$CODE" = "200" ] || { unset HASS_TOKEN; fail "Home Assistant answered ${CODE:-nothing}"; }

# Home Assistant answers 200 before the plug reports back: read the state to be sure.
STATE=""
for _ in 1 2 3 4 5; do
  sleep 1
  STATE="$(printf 'header = "Authorization: Bearer %s"\n' "$HASS_TOKEN" | curl -sS -m 5 -K - "$HA_URL/api/states/$ENTITY" 2>/dev/null \
    | sed -n 's/.*"state":"\([^"]*\)".*/\1/p')"
  [ "$STATE" = "on" ] && break
done
unset HASS_TOKEN
[ "$STATE" = "on" ] || fail "the switch reports '${STATE:-unknown}'"
logger -t ha-switch-on -- "entity=$ENTITY result=on"
say "$LABEL is on"
