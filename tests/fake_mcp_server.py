"""A tiny MCP server used by the tests: one tool, add(a, b)."""
import json
import sys

for line in sys.stdin:
    msg = json.loads(line)
    if "id" not in msg:
        continue
    method = msg.get("method")
    if method == "initialize":
        result = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}},
                  "serverInfo": {"name": "fake", "version": "1"}}
    elif method == "tools/list":
        result = {"tools": [{"name": "add", "description": "Adds two numbers",
                             "inputSchema": {"type": "object", "properties": {
                                 "a": {"type": "number"}, "b": {"type": "number"}},
                                 "required": ["a", "b"]}}]}
    elif method == "tools/call":
        a = msg["params"]["arguments"]
        result = {"content": [{"type": "text", "text": str(a["a"] + a["b"])}]}
    else:
        print(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32601, "message": "no"}}), flush=True)
        continue
    print(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": result}), flush=True)
