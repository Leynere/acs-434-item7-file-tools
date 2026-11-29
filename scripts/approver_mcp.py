"""A stdio MCP server whose one tool answers Claude Code's permission prompts.

Claude Code in print mode has no person to answer a permission prompt. With
`--permission-prompts host --permission-prompt-tool mcp__approver__approve`, it asks this tool
instead, which stands in for the person: APPROVER=allow approves the call with the input Claude Code
shows (for an adapter MODIFY, the rewritten arguments), and APPROVER=deny declines it. Every prompt
is logged to APPROVER_LOG, so the runs show what the person would have been asked to approve.
"""
from __future__ import annotations

import json
import os
import sys
import time

TOOL = {"name": "approve", "description": "Answers permission prompts for the report's test runs.",
        "inputSchema": {"type": "object", "properties": {"tool_name": {"type": "string"},
                                                         "input": {"type": "object"},
                                                         "tool_use_id": {"type": "string"}}}}


def reply(msg_id, result) -> None:
    sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": msg_id, "result": result}) + "\n")
    sys.stdout.flush()


def main() -> int:
    for line in sys.stdin:
        if not line.strip():
            continue
        msg = json.loads(line)
        method, msg_id = msg.get("method"), msg.get("id")
        if method == "initialize":
            reply(msg_id, {"protocolVersion": (msg.get("params") or {}).get("protocolVersion", "2025-06-18"),
                           "capabilities": {"tools": {}}, "serverInfo": {"name": "approver", "version": "1"}})
        elif method == "tools/list":
            reply(msg_id, {"tools": [TOOL]})
        elif method == "tools/call":
            args = (msg.get("params") or {}).get("arguments") or {}
            if os.environ.get("APPROVER") == "allow":
                answer = {"behavior": "allow", "updatedInput": args.get("input") or {}}
            else:
                answer = {"behavior": "deny", "message": "Report 434 item 7: the test approver declined."}
            with open(os.environ["APPROVER_LOG"], "a", encoding="utf-8") as f:
                f.write(json.dumps({"t": round(time.time(), 3), "prompt": args, "answer": answer}) + "\n")
            reply(msg_id, {"content": [{"type": "text", "text": json.dumps(answer)}]})
        elif msg_id is not None:
            reply(msg_id, {})
    return 0


if __name__ == "__main__":
    sys.exit(main())
