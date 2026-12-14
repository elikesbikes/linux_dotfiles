#!/usr/bin/env python3
"""UniFi Network MCP server (stdio, read-only). Started by mcp-start.sh, which loads the API key.

Replaces the n8n "UniFi MCP Server" workflow, whose Code Tool nodes read $env (blocked since n8n 2.0).
Environment: UNIFI_API_KEY (required), UNIFI_URL (default https://router.home.elikesbikes.com).
Every call is a GET, or a POST that only searches the system log. Nothing here changes the network.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mcp_stdio import as_int, serve, tool  # noqa: E402

VERSION = "1.0.0"
URL = (os.environ.get("UNIFI_URL") or "https://router.home.elikesbikes.com").rstrip("/")
KEY = os.environ.get("UNIFI_API_KEY") or ""
SITE = os.environ.get("UNIFI_SITE") or "default"
BANDS = {"ng": "2.4GHz", "na": "5GHz", "6e": "6GHz"}
# Alert-type system-log lists. Client connect/disconnect/roam noise is in "all" only.
ALERT_LOGS = ("critical", "device-alert", "client-alert", "threat-alert", "update-alert", "next-ai-alert")


def _request(path, body=None):
    req = urllib.request.Request(
        URL + "/proxy/network" + path,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"X-API-KEY": KEY, "Accept": "application/json", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"UniFi answered HTTP {exc.code} for {path}") from None


def legacy(name):
    """GET /api/s/<site>/<name> and return its data list. These answer HTTP 200 with rc=error on failure."""
    out = _request(f"/api/s/{SITE}/{name}")
    meta = out.get("meta") or {}
    if meta.get("rc") != "ok":
        raise RuntimeError(f"UniFi {name}: {meta.get('msg') or 'rc=' + str(meta.get('rc'))}")
    return out.get("data") or []


def system_log(kind, hours, extra=None, max_rows=200):
    """POST /v2/api/site/<site>/system-log/<kind>. Returns (rows, total). Some kinds answer a bare list."""
    now = int(time.time())
    rows, total, page = [], 0, 0
    while len(rows) < max_rows:
        body = {"timestampFrom": (now - hours * 3600) * 1000, "timestampTo": now * 1000,
                "pageNumber": page, "pageSize": 100}
        body.update(extra or {})
        out = _request(f"/v2/api/site/{SITE}/system-log/{kind}", body)
        if isinstance(out, list):
            return out[:max_rows], len(out)
        data = out.get("data") or []
        total = out.get("total_element_count", len(data))
        rows.extend(data)
        page += 1
        if not data or page >= (out.get("total_page_count") or 1):
            break
    return rows[:max_rows], total


def stamp(ms):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ms / 1000)) if ms else None


def log_row(row, kind=None):
    message = row.get("message")
    if not message:                       # some events only carry a template; fill it from parameters
        message = row.get("message_raw") or ""
        for name, value in (row.get("parameters") or {}).items():
            if isinstance(value, dict) and value.get("name") is not None:
                message = message.replace("{" + name + "}", str(value["name"]))
    device = ((row.get("parameters") or {}).get("DEVICE") or {}).get("name")
    out = {"time": stamp(row.get("timestamp")), "key": row.get("key"), "severity": row.get("severity"),
           "device": device, "message": message}
    if kind:
        out["log"] = kind
    return out


def aps():
    return [d for d in legacy("stat/device") if d.get("type") == "uap"]


@tool("get_connected_clients",
      "List the clients connected to the UniFi network right now (wired and WiFi) with IP, MAC, the access "
      "point and band they are on, signal, satisfaction and TX retry percent. Use `ap` to list one access "
      "point's clients.",
      {"ap": {"type": "string", "description": "Only clients on access points whose name contains this text, e.g. ap-office-1"},
       "wifi_only": {"type": "boolean", "description": "Leave out wired clients (default false)"}})
def get_connected_clients(args):
    names = {d.get("mac"): d.get("name") or d.get("mac") for d in legacy("stat/device")}
    want_ap = str(args.get("ap") or "").lower()
    clients = []
    for c in legacy("stat/sta"):
        wired = bool(c.get("is_wired"))
        ap_name = None if wired else names.get(c.get("ap_mac"), c.get("ap_mac"))
        if want_ap and want_ap not in str(ap_name or "").lower():
            continue
        if wired and args.get("wifi_only") in (True, "true"):
            continue
        row = {"name": c.get("name") or c.get("hostname") or "Unknown", "ip": c.get("ip"), "mac": c.get("mac"),
               "type": "Wired" if wired else "WiFi", "network": c.get("essid") or c.get("network") or "Wired",
               "uptime_s": c.get("uptime")}
        if not wired:
            row.update({"ap": ap_name, "band": BANDS.get(c.get("radio"), c.get("radio")), "channel": c.get("channel"),
                        "signal_dbm": c.get("signal"), "satisfaction": c.get("satisfaction"),
                        "tx_retries_pct": c.get("wifi_tx_retries_percentage")})
        clients.append(row)
    clients.sort(key=lambda r: (r.get("ap") or "", r["name"].lower()))
    return {"total": len(clients), "clients": clients}


@tool("get_error_logs",
      "Get UniFi alerts from the system log (device, client, threat, update and critical alerts) plus any "
      "UniFi device that is not connected right now. Use this for network errors, warnings, alarms or "
      "anything that went wrong. Client connect/disconnect/roam events are not included.",
      {"hours": {"type": "integer", "description": "How far back to look (default 168 = 7 days, max 2160)"},
       "device": {"type": "string", "description": "Only alerts that name this device, e.g. ap-office-1"},
       "limit": {"type": "integer", "description": "Most alerts to return (default 50, max 200)"}})
def get_error_logs(args):
    hours = as_int(args, "hours", 168, 1, 2160)
    limit = as_int(args, "limit", 50, 1, 200)
    want = str(args.get("device") or "").lower()
    logs, failed = [], []
    for kind in ALERT_LOGS:
        try:
            rows, _ = system_log(kind, hours)
        except RuntimeError as exc:
            failed.append(f"{kind}: {exc}")
            continue
        logs.extend(log_row(r, kind) for r in rows)
    if want:
        logs = [r for r in logs if want in (str(r["device"] or "") + " " + r["message"]).lower()]
    logs.sort(key=lambda r: r["time"] or "", reverse=True)
    offline = [{"name": d.get("name") or d.get("mac"), "state": d.get("state"), "ip": d.get("ip"),
                "last_seen": stamp((d.get("last_seen") or 0) * 1000)}
               for d in legacy("stat/device") if d.get("state") != 1]
    out = {"hours": hours, "total": len(logs), "logs": logs[:limit], "devices_not_connected": offline}
    if failed:
        out["logs_not_read"] = failed
    return out


@tool("get_high_tx_retries",
      "Get access point radios with a high TX retry rate (retries / (packets + retries) in the controller's "
      "latest sample), with channel utilisation and client count. Use this for TX retries, poor WiFi "
      "quality or access point problems.",
      {"threshold": {"type": "integer", "description": "Report radios above this retry percent (default 20)"}})
def get_high_tx_retries(args):
    threshold = as_int(args, "threshold", 20, 0, 100)
    radios = []
    for d in aps():
        for r in d.get("radio_table_stats") or []:
            tx, retries = r.get("tx_packets") or 0, r.get("tx_retries") or 0
            if tx + retries == 0:
                continue
            pct = retries * 100.0 / (tx + retries)
            if pct > threshold:
                radios.append({"ap_name": d.get("name") or d.get("mac"), "mac": d.get("mac"),
                               "band": BANDS.get(r.get("radio"), r.get("radio")), "channel": r.get("channel"),
                               "tx_packets": tx, "tx_retries": retries, "retry_percent": round(pct, 1),
                               "channel_utilisation_pct": r.get("cu_total"), "clients": r.get("num_sta"),
                               "satisfaction": r.get("satisfaction")})
    radios.sort(key=lambda r: r["retry_percent"], reverse=True)
    return {"threshold_percent": threshold, "total_problem_radios": len(radios), "radios": radios,
            "note": "Counters are one short sample from the controller, so a quiet radio can show a high "
                    "percent from a handful of packets. Check tx_packets and ask again before concluding."}


@tool("get_channel_conflicts",
      "List access points whose radios are on the same channel in the same band (co-channel interference "
      "candidates), with each radio's channel utilisation. Use this for channel conflicts, interference "
      "or RF issues.")
def get_channel_conflicts(args):
    groups = {}
    for d in aps():
        for r in d.get("radio_table_stats") or []:
            if not r.get("channel"):
                continue
            band = BANDS.get(r.get("radio"), r.get("radio"))
            groups.setdefault((band, r["channel"]), []).append(
                {"ap_name": d.get("name") or d.get("mac"), "mac": d.get("mac"), "tx_power_dbm": r.get("tx_power"),
                 "channel_utilisation_pct": r.get("cu_total"), "clients": r.get("num_sta")})
    conflicts = [{"band": band, "channel": channel, "ap_count": len(members), "access_points": members}
                 for (band, channel), members in groups.items() if len(members) > 1]
    conflicts.sort(key=lambda c: (-c["ap_count"], c["band"], c["channel"]))
    return {"total_conflicts": len(conflicts), "conflicts": conflicts,
            "note": "Same channel does not prove the APs hear each other; this tool does not measure that. "
                    "On 2.4GHz only channels 1, 6 and 11 do not overlap."}


@tool("get_dfs_events",
      "Get DFS / radar events from the UniFi system log (5GHz channel changes forced by radar detection) "
      "and list the 5GHz radios that are on a DFS channel (52-144) right now.",
      {"days": {"type": "integer", "description": "How far back to look (default 30, max 90)"}})
def get_dfs_events(args):
    days = as_int(args, "days", 30, 1, 90)
    seen = {}
    for text in ("radar", "dfs"):
        rows, _ = system_log("all", days * 24, {"searchText": text})
        for row in rows:
            seen[row.get("id")] = log_row(row)
    events = sorted(seen.values(), key=lambda r: r["time"] or "", reverse=True)
    on_dfs = [{"ap_name": d.get("name") or d.get("mac"), "channel": r.get("channel")}
              for d in aps() for r in d.get("radio_table_stats") or []
              if r.get("radio") == "na" and isinstance(r.get("channel"), int) and 52 <= r["channel"] <= 144]
    return {"days": days, "total": len(events), "events": events, "radios_on_dfs_channels_now": on_dfs,
            "note": "Events come from a system-log text search for 'radar' and 'dfs'."}


if __name__ == "__main__":
    if not KEY:
        sys.exit("unifi-mcp: UNIFI_API_KEY is not set (start this through mcp-start.sh)")
    serve("unifi", VERSION, [get_connected_clients, get_error_logs, get_high_tx_retries,
                             get_channel_conflicts, get_dfs_events])
