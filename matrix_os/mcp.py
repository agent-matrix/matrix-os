"""The Model Context Protocol, as far as a small tool server needs it. Standard library only.

Used by scripts/matrix_os_mcp.py (stdio, for Claude Code in this repository)
and by the gateway's /mcp address (Streamable HTTP without sessions).
"""
from __future__ import annotations

import json

PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")
READ, WRITE = {"readOnlyHint": True}, {"readOnlyHint": False, "destructiveHint": False}
TEXT = {"type": "string"}


def schema(required=(), **properties):
    return {"type": "object", "properties": properties, "required": list(required), "additionalProperties": False}


def error(mid, code, message):
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}


def respond(msg, tools, instructions):
    """The answer to one message, or None for a notification.
    tools: name -> (function(arguments), annotations, description, schema)."""
    if not isinstance(msg, dict) or not isinstance(msg.get("params") or {}, dict):
        return error(None, -32600, "invalid request")
    mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
    if mid is None:
        return None
    if method == "initialize":
        asked = params.get("protocolVersion")
        result = {"protocolVersion": asked if asked in PROTOCOLS else PROTOCOLS[0], "capabilities": {"tools": {}},
                  "serverInfo": {"name": "matrix-os", "version": "1.1.0"}, "instructions": instructions}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": [{"name": n, "description": d, "inputSchema": s, "annotations": a}
                            for n, (_, a, d, s) in tools.items()]}
    elif method == "tools/call":
        name, arguments = params.get("name"), params.get("arguments") or {}
        if name not in tools or not isinstance(arguments, dict):
            return error(mid, -32602, "unknown tool or invalid arguments")
        try:
            text, failed = json.dumps(tools[name][0](arguments), indent=2, ensure_ascii=False), False
        except Exception as exc:  # a tool's error is a result, not a protocol error
            text, failed = (f"missing {exc}" if isinstance(exc, KeyError) else str(exc) or type(exc).__name__), True
        result = {"content": [{"type": "text", "text": text}], "isError": failed}
    else:
        return error(mid, -32601, f"method not found: {method}")
    return {"jsonrpc": "2.0", "id": mid, "result": result}
