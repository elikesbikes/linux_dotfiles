"""Minimal MCP server over stdio (JSON-RPC 2.0, one JSON message per line). Standard library only.

Used by unifi_mcp.py and graylog_wifi_mcp.py so they run on any host with python3 and need no
node_modules. stdout is the protocol channel: nothing else may print to it (use stderr).
"""
import json
import sys

DEFAULT_PROTOCOL = "2025-06-18"


def tool(name, description, properties=None, required=()):
    """Decorator: attach the MCP tool definition to a function taking one dict of arguments."""
    def wrap(fn):
        fn.mcp = {"name": name, "description": description,
                  "inputSchema": {"type": "object", "properties": properties or {},
                                  "required": list(required)}}
        return fn
    return wrap


def _send(message):
    sys.stdout.write(json.dumps(message, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def serve(name, version, tools):
    by_name = {t.mcp["name"]: t for t in tools}
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        if not isinstance(msg, dict):
            continue
        mid, method = msg.get("id"), msg.get("method")
        if method is None or mid is None:        # notification, or a reply to something we never sent
            continue
        params = msg.get("params") or {}
        if method == "initialize":
            result = {"protocolVersion": params.get("protocolVersion") or DEFAULT_PROTOCOL,
                      "capabilities": {"tools": {}},
                      "serverInfo": {"name": name, "version": version}}
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": [t.mcp for t in tools]}
        elif method == "tools/call":
            fn = by_name.get(params.get("name"))
            if fn is None:
                _send({"jsonrpc": "2.0", "id": mid,
                       "error": {"code": -32602, "message": f"unknown tool: {params.get('name')}"}})
                continue
            try:
                text, failed = fn(params.get("arguments") or {}), False
            except Exception as exc:             # a tool failure is a result, not a protocol error
                text, failed = f"{type(exc).__name__}: {exc}", True
            if not isinstance(text, str):
                text = json.dumps(text, separators=(",", ":"), default=str)
            result = {"content": [{"type": "text", "text": text}], "isError": failed}
        else:
            _send({"jsonrpc": "2.0", "id": mid,
                   "error": {"code": -32601, "message": f"method not found: {method}"}})
            continue
        _send({"jsonrpc": "2.0", "id": mid, "result": result})


def as_int(args, key, default, low, high):
    """Read an integer argument (clients sometimes send numbers as strings) and clamp it."""
    try:
        value = int(args.get(key, default))
    except (TypeError, ValueError):
        value = default
    return max(low, min(high, value))
