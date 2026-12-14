#!/usr/bin/env python3
"""Graylog WiFi MCP server (stdio, read-only): searches the access points' syslog in Graylog.

Replaces the n8n "Graylog WiFi MCP Server" workflow, whose Code Tool nodes read $env (blocked since
n8n 2.0) and pointed at Graylog's old address.
Environment: GRAYLOG_USER and GRAYLOG_PASSWORD (required), GRAYLOG_URL (default
https://graylog.home.elikesbikes.com), GRAYLOG_WIFI_SCOPE (default: every source named ap-*).
"""
import base64
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mcp_stdio import as_int, serve, tool  # noqa: E402

VERSION = "1.0.0"
URL = (os.environ.get("GRAYLOG_URL") or "https://graylog.home.elikesbikes.com").rstrip("/")
USER = os.environ.get("GRAYLOG_USER") or ""
PASSWORD = os.environ.get("GRAYLOG_PASSWORD") or ""
# The UniFi access points send syslog with source "<ap name>.localdomain" (ap-office-1.localdomain ...).
SCOPE = os.environ.get("GRAYLOG_WIFI_SCOPE") or r"source:ap\-*"
LEVELS = {0: "EMERGENCY", 1: "ALERT", 2: "CRITICAL", 3: "ERROR", 4: "WARNING", 5: "NOTICE", 6: "INFO", 7: "DEBUG"}
AP_PROPERTY = {"type": "string", "description": "Only this access point, by name, e.g. ap-office-1"}


def scope(args):
    ap = re.sub(r"[^A-Za-z0-9_-]", "", str(args.get("ap") or ""))
    return "source:" + ap.replace("-", r"\-") + "*" if ap else SCOPE


def search(query, minutes, limit):
    params = urllib.parse.urlencode({"query": query, "range": minutes * 60, "limit": limit,
                                     "fields": "timestamp,source,message,level", "sort": "timestamp:desc"})
    token = base64.b64encode(f"{USER}:{PASSWORD}".encode()).decode()
    req = urllib.request.Request(URL + "/api/search/universal/relative?" + params, headers={
        "Authorization": "Basic " + token, "Accept": "application/json", "X-Requested-By": "graylog-wifi-mcp"})
    try:
        with urllib.request.urlopen(req, timeout=40) as resp:
            out = json.load(resp)
    except urllib.error.HTTPError as exc:
        detail = ""
        if exc.code == 400:                       # a bad query: Graylog says what is wrong with it
            detail = ": " + exc.read(400).decode("utf-8", "replace")
        elif exc.code == 500:                     # seen for unbalanced brackets and some OR queries
            detail = " (Graylog answers 500 to queries it cannot parse: check brackets and quotes)"
        raise RuntimeError(f"Graylog answered HTTP {exc.code}{detail}") from None
    return out.get("total_results", 0), [m.get("message") or {} for m in out.get("messages") or []]


def render(total, messages, what, minutes):
    if not messages:
        return f"No logs found for {what} in the last {minutes} minutes."
    lines = []
    for m in messages:
        level = LEVELS.get(m.get("level"), "NO-LEVEL")   # driver lines arrive with level -1
        source = str(m.get("source") or "").replace(".localdomain", "")
        lines.append(f"[{m.get('timestamp')}] {level} | {source} | {str(m.get('message') or '')[:500]}")
    return (f"Found {total} log entries for {what} in the last {minutes} minutes "
            f"(showing the newest {len(messages)}, times are UTC):\n\n" + "\n".join(lines))


@tool("get_wifi_errors",
      "Get recent error and warning lines from the UniFi access points' syslog in Graylog. Driver lines "
      "that carry no syslog level are not included; use search_wifi_logs for those.",
      {"minutes": {"type": "integer", "description": "How far back to search (default 60, max 10080)"},
       "min_level": {"type": "integer", "description": "Highest syslog level number to include: 0=Emergency 1=Alert 2=Critical 3=Error 4=Warning (default 3)"},
       "ap": AP_PROPERTY,
       "limit": {"type": "integer", "description": "Most lines to return (default 50, max 500)"}})
def get_wifi_errors(args):
    minutes = as_int(args, "minutes", 60, 1, 10080)
    level = as_int(args, "min_level", 3, 0, 7)
    total, messages = search(f"{scope(args)} AND level:[0 TO {level}]", minutes, as_int(args, "limit", 50, 1, 500))
    return render(total, messages, f"level {level} ({LEVELS[level]}) or worse", minutes)


@tool("search_wifi_logs",
      "Search the UniFi access points' syslog in Graylog with a Graylog query, for example: deauth, "
      "disassoc, \"auth fail\", \"beacon loss\", a client MAC in quotes (\"aa:bb:cc:dd:ee:ff\"), or "
      "terms joined with AND / OR / NOT.",
      {"query": {"type": "string", "description": "Graylog search terms"},
       "minutes": {"type": "integer", "description": "How far back to search (default 60, max 10080)"},
       "limit": {"type": "integer", "description": "Most lines to return (default 50, max 500)"},
       "ap": AP_PROPERTY},
      required=("query",))
def search_wifi_logs(args):
    terms = str(args.get("query") or "").strip()
    if not terms:
        raise ValueError("query is required")
    minutes = as_int(args, "minutes", 60, 1, 10080)
    total, messages = search(f"{scope(args)} AND ({terms})", minutes, as_int(args, "limit", 50, 1, 500))
    return render(total, messages, f"query {terms!r}", minutes)


if __name__ == "__main__":
    if not (USER and PASSWORD):
        sys.exit("graylog-wifi-mcp: GRAYLOG_USER / GRAYLOG_PASSWORD are not set (start this through mcp-start.sh)")
    serve("graylog-wifi", VERSION, [get_wifi_errors, search_wifi_logs])
