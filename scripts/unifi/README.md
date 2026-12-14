# unifi

Two read-only MCP servers for Claude Code, started by one wrapper:

| Command | Server | Tools |
|---|---|---|
| `mcp-start.sh unifi` | `unifi_mcp.py` | `get_connected_clients`, `get_error_logs`, `get_high_tx_retries`, `get_channel_conflicts`, `get_dfs_events` |
| `mcp-start.sh graylog-wifi` | `graylog_wifi_mcp.py` | `get_wifi_errors`, `search_wifi_logs` |

Both are plain `python3` (standard library only, no `pip` or `npm` install). `mcp_stdio.py` is the small MCP
stdio layer they share.

## Why they exist

Until 2026-12-14 both were n8n workflows ("UniFi MCP Server", "Graylog WiFi MCP Server") made of Code Tool
nodes that read `$env.UNIFI_PASSWORD` / `$env.GRAYLOG_TOKEN`. Every call failed:

- n8n 2.0 blocks environment variables in Code nodes by default (`N8N_BLOCK_ENV_ACCESS_IN_NODE=true`), so the
  UniFi tools answered `access to env vars denied`.
- The secrets had also been removed from the n8n container when they moved to Proton Pass.
- The Graylog workflow pointed at Graylog's old address.
- The UniFi workflow used `stat/alarm` and `stat/event`, which this UniFi Network version no longer serves
  (`stat/alarm` answers `rc=error`, `stat/event` answers `api.err.NotFound`).

## Secrets

Loaded from Proton Pass at start with the host's own PAT (`pp_load`), passed to python in the environment,
never written to a file:

| Server | Proton Pass item (HOMELAB, `note` field) |
|---|---|
| unifi | `unifi - UNIFI_LOCAL_API_KEY` (sent as `X-API-KEY`) |
| graylog-wifi | `MCC - GRAYLOG_USER - v2`, `MCC - GRAYLOG_PASSWORD - v2` (HTTP Basic) |

The Graylog login is MCC's service account, which is a Graylog admin. The server only runs searches.

## Registration

Claude Code reads user-scope MCP servers from `~/.claude.json` (not in this repo), so register once per host:

```bash
claude mcp remove unifi -s user; claude mcp remove graylog-wifi -s user
claude mcp add -s user unifi -- "$HOME/scripts/unifi/mcp-start.sh" unifi
claude mcp add -s user graylog-wifi -- "$HOME/scripts/unifi/mcp-start.sh" graylog-wifi
```

`.claude/settings.json` in this repo carries the same two entries next to `uptime-kuma`. A running session
keeps its old servers: start a new session (or `/mcp` → reconnect) to pick them up.

## What each tool reads

- `get_connected_clients`, `get_high_tx_retries`, `get_channel_conflicts`: `GET /proxy/network/api/s/default/stat/sta`
  and `stat/device`. Channel conflicts use each radio's live channel (`radio_table_stats`), because the
  configured channel is often `auto`.
- `get_error_logs`: `POST /proxy/network/v2/api/site/default/system-log/<kind>` for `critical`, `device-alert`,
  `client-alert`, `threat-alert`, `update-alert` and `next-ai-alert`, plus devices whose state is not connected.
- `get_dfs_events`: the `all` system log with `searchText` `radar` and `dfs`.
- `get_wifi_errors`, `search_wifi_logs`: Graylog `GET /api/search/universal/relative`, limited to sources
  named `ap-*` (the access points' syslog). Override with `GRAYLOG_WIFI_SCOPE`.

## Gotchas

- Nothing may print to stdout, because stdout is the MCP protocol channel.
- Nothing before `python3` may read stdin, so `pp_load` gets `</dev/null`.
- Start takes about 10 s (unifi) to 15 s (graylog-wifi): that is the Proton Pass login and item reads.
- The system-log `searchText` filter is not documented; no radar event existed to confirm that it matches
  one. An empty `get_dfs_events` therefore means "nothing matched", not proof of no radar event.
- Access point driver lines reach Graylog without a syslog level (`-1`). `get_wifi_errors` skips them;
  `search_wifi_logs` finds them and shows them as `NO-LEVEL`.
- Graylog answers HTTP 500 to a query it cannot parse (for example unbalanced brackets).

## Tested (2026-12-14, tars)

Through `mcp-start.sh`, with a test client speaking MCP over stdio: `initialize`, `tools/list`, every tool
with live data, the `ap` / `device` filters, a number sent as a string, an unknown tool, an unknown method,
an empty and a malformed Graylog query, and a wrong server name (exit 2). Not tested: a real DFS event, and
a UniFi device that is offline (`devices_not_connected` was empty).
