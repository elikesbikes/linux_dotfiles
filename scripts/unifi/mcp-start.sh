#!/usr/bin/env bash
# Start the UniFi or the Graylog WiFi MCP server (stdio) for Claude Code.
#
#   mcp-start.sh unifi          -> unifi_mcp.py          (5 tools, UniFi Network API, read-only)
#   mcp-start.sh graylog-wifi   -> graylog_wifi_mcp.py   (2 tools, access point syslog in Graylog)
#
# Why a wrapper (2026-12-14): the secrets must not sit in settings.json or any file (no plaintext
# secrets rule), so they are loaded from Proton Pass at start with this host's own PAT.
# Nothing may be printed to stdout (the MCP protocol channel), and nothing before python may read
# stdin (pp_load gets </dev/null), or the client's first message is lost.
set -euo pipefail

here=$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)
which=${1:-}
log() { echo "${which:-unifi}-mcp: $*" >&2; }

export PROTON_PASS_AGENT_REASON="${which} MCP server on $(hostname -s)"
# shellcheck source=/dev/null
source "$HOME/scripts/proton-pass/pass-secrets.sh"

case "$which" in
  unifi)
    pp_load claude-unifi-mcp "UniFi MCP" \
      "UNIFI_API_KEY|unifi - UNIFI_LOCAL_API_KEY|note" </dev/null >/dev/null 2>&1 \
      || { log "could not load the UniFi API key from Proton Pass"; exit 1; }
    export UNIFI_API_KEY
    exec python3 "$here/unifi_mcp.py"
    ;;
  graylog-wifi)
    pp_load claude-graylog-wifi-mcp "Graylog WiFi MCP" \
      "GRAYLOG_USER|MCC - GRAYLOG_USER - v2|note" \
      "GRAYLOG_PASSWORD|MCC - GRAYLOG_PASSWORD - v2|note" </dev/null >/dev/null 2>&1 \
      || { log "could not load the Graylog login from Proton Pass"; exit 1; }
    export GRAYLOG_USER GRAYLOG_PASSWORD
    exec python3 "$here/graylog_wifi_mcp.py"
    ;;
  *)
    echo "usage: mcp-start.sh unifi|graylog-wifi" >&2
    exit 2
    ;;
esac
