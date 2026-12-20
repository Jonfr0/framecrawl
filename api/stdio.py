"""Run the self-hosted MCP tools over newline-delimited JSON-RPC."""

import asyncio
import json
import sys
from contextlib import redirect_stdout

from fastapi import HTTPException

from .server import mcp_endpoint


async def handle(line: str) -> str | None:
    def error(code, message, request_id=None):
        return json.dumps({"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}})

    try:
        request = json.loads(line)
    except ValueError:
        return error(-32700, "Parse error")
    if not isinstance(request, dict) or request.get("jsonrpc") != "2.0" or not isinstance(request.get("method"), str):
        return error(-32600, "Invalid Request")
    if "id" not in request:
        return None  # Notifications do not have responses.
    if request["method"] == "ping":
        return json.dumps({"jsonrpc": "2.0", "id": request["id"], "result": {}})
    try:
        response = await mcp_endpoint(request, authorization=None)
        return response.body.decode("utf-8")
    except HTTPException:
        return error(-32000, "Access denied", request["id"])
    except Exception:
        return error(-32603, "Internal error", request["id"])


async def main():
    # Keep library progress messages off the protocol stream.
    output = sys.stdout
    with redirect_stdout(sys.stderr):
        for line in sys.stdin:
            reply = await handle(line)
            if reply is not None:
                print(reply, file=output, flush=True)


if __name__ == "__main__":
    asyncio.run(main())
