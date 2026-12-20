"""Optional OpenAlex MCP server using Jarvis's Python environment."""

import json
import sys

from . import papers


SEARCH = {
    "name": "search",
    "description": "Find public paper metadata in OpenAlex.",
    "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
}


def handle(message):
    method = message.get("method")
    if method == "initialize":
        return {"protocolVersion": "2025-06-18", "serverInfo": {"name": "openalex", "version": "1"},
                "capabilities": {"tools": {}}}
    if method == "tools/list":
        return {"tools": [SEARCH]}
    params = message.get("params") or {}
    if method != "tools/call" or params.get("name") != SEARCH["name"]:
        return None
    try:
        query = papers.search_words((params.get("arguments") or {}).get("query"))
        result = papers.fetch(query, sources=("OpenAlex",))
        return {"content": [{"type": "text", "text": result["text"]}]}
    except ValueError as exc:
        return {"isError": True, "content": [{"type": "text", "text": str(exc)}]}


def main():
    for line in sys.stdin:
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        if not isinstance(msg, dict) or "id" not in msg:
            continue
        result = handle(msg)
        reply = {"jsonrpc": "2.0", "id": msg["id"]}
        if result is None:
            reply["error"] = {"code": -32601, "message": "Method not found"}
        else:
            reply["result"] = result
        print(json.dumps(reply), flush=True)


if __name__ == "__main__":
    main()
