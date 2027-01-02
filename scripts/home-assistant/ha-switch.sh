#!/usr/bin/env bash
# Turn one Home Assistant switch on or off, or flip it, and show a desktop notice. Made for a keyboard shortcut.
#   ha-switch.sh <on|off|toggle> <switch entity> [label]
#   ha-switch.sh toggle switch.kasa_office_sempra_montors "Sempra monitor"
# The Home Assistant token comes from Proton Pass at run time (pp_load, this computer's own token); nothing is stored
# on disk. Only entities that start with "switch." are accepted. Every use is written to syslog (tag ha-switch).
# v1.1.0
set -uo pipefail

ACTION="${1:-}"
ENTITY="${2:-}"
LABEL="${3:-$ENTITY}"
HA_URL="${HA_URL:-https://ha.home.elikesbikes.com}"

say() { command -v notify-send >/dev/null 2>&1 && notify-send -a "Home Assistant" "$1" "${2:-}" || true; echo "$1 ${2:-}"; }
fail() { logger -t ha-switch -- "entity=$ENTITY action=$ACTION result=FAILED reason=$1"; say "$LABEL: not changed" "$1"; exit 1; }
usage() { echo "usage: ha-switch.sh <on|off|toggle> <switch entity> [label]" >&2; exit 2; }

case "$ACTION" in on|off|toggle) ;; *) usage ;; esac
case "$ENTITY" in
  switch.*[!a-z0-9_]*|switch.) fail "not a valid switch name" ;;
  switch.*) ;;
  *) usage ;;
esac

# shellcheck disable=SC1091
source "$HOME/scripts/proton-pass/pass-secrets.sh" || fail "Proton Pass helper missing"
pp_load ha-switch "Keyboard shortcut: $ACTION $ENTITY" "HASS_TOKEN|homeassistant - HASS_TOKEN|note" >/dev/null 2>&1
[ -n "${HASS_TOKEN:-}" ] || fail "no Home Assistant token from Proton Pass"

# The token goes to curl on stdin (a config line), never on the command line.
ha() { printf 'header = "Authorization: Bearer %s"\n' "$HASS_TOKEN" | curl -sS -K - "$@" 2>/dev/null; }
state() { ha -m 5 "$HA_URL/api/states/$ENTITY" | sed -n 's/.*"state":"\([^"]*\)".*/\1/p'; }

WANT="$ACTION"
if [ "$ACTION" = "toggle" ]; then
  NOW="$(state)"
  case "$NOW" in
    on)  WANT="off" ;;
    off) WANT="on" ;;
    *)   unset HASS_TOKEN; fail "the switch reports '${NOW:-nothing}', so it was left alone" ;;
  esac
fi

CODE="$(ha -m 10 -o /dev/null -w '%{http_code}' -H 'Content-Type: application/json' \
  -d "{\"entity_id\":\"$ENTITY\"}" "$HA_URL/api/services/switch/turn_$WANT")"
[ "$CODE" = "200" ] || { unset HASS_TOKEN; fail "Home Assistant answered ${CODE:-nothing}"; }

# Home Assistant answers 200 before the plug reports back, and this plug's state follows about 7 s later (measured
# 2027-01-01). Turning the Sempra plug off also cuts the laptop's wired network (the adapter sits in that monitor), so
# the first reads can fail while it moves to Wi-Fi. Read for up to 20 s before calling it a failure.
STATE=""
for _ in $(seq 1 20); do
  sleep 1
  STATE="$(state)"
  [ "$STATE" = "$WANT" ] && break
done
unset HASS_TOKEN
[ "$STATE" = "$WANT" ] || fail "the switch reports '${STATE:-unknown}', not '$WANT'"
logger -t ha-switch -- "entity=$ENTITY action=$ACTION result=$WANT"
say "$LABEL is $WANT"
