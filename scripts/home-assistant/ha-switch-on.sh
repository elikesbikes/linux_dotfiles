#!/usr/bin/env bash
# Kept for old shortcuts: same as `ha-switch.sh on <switch entity> [label]`. v1.1.0
[ $# -ge 1 ] || { echo "usage: ha-switch-on.sh <switch entity> [label]" >&2; exit 2; }
exec "$(dirname "$(readlink -f "$0")")/ha-switch.sh" on "$@"
