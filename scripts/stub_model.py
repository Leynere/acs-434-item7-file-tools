"""Scripted Anthropic Messages (/v1/messages) endpoint: the only faked component.

Adapted from adapters/scripts/stub-anthropic-endpoint.py (merged in PR #522). Instead of
truncating a Write, it plays one fixed script of tool calls per scenario (scenarios.py), so every
run asks Claude Code for exactly the same calls. The next call is chosen by how many tool_result
blocks the conversation already holds. When the script is done, the model answers "Done." A
request that offers no tools gets a one-word text. If Claude Code does not offer the tool a call
needs, the model answers "TOOL-NOT-OFFERED: <name>" instead, so the run records that.

Environment: SCENARIO, WORK (absolute path of the work directory), BENCH_LOG (every request, the
tools offered and the tool_result blocks it carries, one JSON line each), and optionally
KILL_GUARDIAN_PID_FILE: when set, the Guardian process named in that file is killed just before
the last call of the script is sent, so that call meets a Guardian that is gone.
Usage: python stub_model.py <port>
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from scenarios import script

_killed = False


def kill_guardian() -> dict:
    global _killed
    path = os.environ.get("KILL_GUARDIAN_PID_FILE")
    if not path or _killed:
        return {}
    _killed = True
    pid = open(path, encoding="utf-8").read().strip()
    r = subprocess.run(["taskkill", "/F", "/T", "/PID", pid], capture_output=True, text=True)
    return {"killed_guardian": pid, "taskkill_exit": r.returncode}


def tool_results(body: dict) -> list[dict]:
    out = []
    for m in body.get("messages") or []:
        c = m.get("content")
        if not isinstance(c, list):
            continue
        for b in c:
            if isinstance(b, dict) and b.get("type") == "tool_result":
                inner = b.get("content")
                if isinstance(inner, list):
                    text = " ".join(x.get("text", "") for x in inner if isinstance(x, dict))
                else:
                    text = str(inner)
                out.append({"tool_use_id": b.get("tool_use_id"), "is_error": b.get("is_error", False),
                            "text": text[:6000]})
    return out


def other_text(body: dict) -> list[str]:
    """Text blocks in the last user turn other than tool results: where Claude Code puts hook messages."""
    msgs = body.get("messages") or []
    if not msgs:
        return []
    c = msgs[-1].get("content")
    if not isinstance(c, list):
        return []
    return [b.get("text", "")[:2000] for b in c if isinstance(b, dict) and b.get("type") == "text"]


def sse(event: str, data: dict) -> bytes:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n".encode()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _log(self, rec: dict) -> None:
        path = os.environ.get("BENCH_LOG")
        if path:
            with open(path, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    def do_GET(self):
        body = json.dumps({"data": [{"id": "bench-model", "object": "model"}], "has_more": False}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except json.JSONDecodeError:
            body = {}
        if "/v1/messages" not in self.path or "count_tokens" in self.path:
            payload = json.dumps({"input_tokens": 10}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        names = [t.get("name", "") for t in (body.get("tools") or []) if isinstance(t, dict)]
        results = tool_results(body)
        steps = script(os.environ["SCENARIO"], os.environ["WORK"])
        extra = {}
        if not names:
            block = ("text", "ok")
        elif len(results) < len(steps):
            tool, args = steps[len(results)]
            if tool not in names:
                block = ("text", f"TOOL-NOT-OFFERED: {tool}")
            else:
                if len(results) == len(steps) - 1:
                    extra = kill_guardian()
                block = ("tool_use", tool, args, f"toolu_item7_{len(results)}")
        else:
            block = ("text", "Done.")
        self._log({"t": round(time.time(), 3), "path": self.path, "stream": bool(body.get("stream")),
                   "tools_offered": names, "answer": block[0] if block[0] == "text" else block[1],
                   "answer_text": block[1] if block[0] == "text" else None,
                   "tool_results_seen": results, "other_text_last_turn": other_text(body), **extra})
        if body.get("stream"):
            self._stream(block)
        else:
            self._json(block)

    def _content(self, block):
        if block[0] == "text":
            return {"type": "text", "text": block[1]}, "end_turn"
        return {"type": "tool_use", "id": block[3], "name": block[1], "input": block[2]}, "tool_use"

    def _json(self, block):
        content, stop = self._content(block)
        payload = json.dumps({"id": "msg_item7", "type": "message", "role": "assistant", "model": "bench-model",
                              "content": [content], "stop_reason": stop, "stop_sequence": None,
                              "usage": {"input_tokens": 12, "output_tokens": 20}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(payload)
        self.close_connection = True

    def _stream(self, block):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.end_headers()
        w = self.wfile.write
        w(sse("message_start", {"type": "message_start", "message": {
            "id": "msg_item7", "type": "message", "role": "assistant", "model": "bench-model", "content": [],
            "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 12, "output_tokens": 1}}}))
        if block[0] == "text":
            w(sse("content_block_start", {"type": "content_block_start", "index": 0,
                                          "content_block": {"type": "text", "text": ""}}))
            w(sse("content_block_delta", {"type": "content_block_delta", "index": 0,
                                          "delta": {"type": "text_delta", "text": block[1]}}))
            stop = "end_turn"
        else:
            w(sse("content_block_start", {"type": "content_block_start", "index": 0, "content_block": {
                "type": "tool_use", "id": block[3], "name": block[1], "input": {}}}))
            w(sse("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": {
                "type": "input_json_delta", "partial_json": json.dumps(block[2])}}))
            stop = "tool_use"
        w(sse("content_block_stop", {"type": "content_block_stop", "index": 0}))
        w(sse("message_delta", {"type": "message_delta", "delta": {"stop_reason": stop, "stop_sequence": None},
                                "usage": {"output_tokens": 20}}))
        w(sse("message_stop", {"type": "message_stop"}))
        self.wfile.flush()
        self.close_connection = True


def main(argv: list[str]) -> int:
    port = int(argv[1])
    print(f"listening on 127.0.0.1:{port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
