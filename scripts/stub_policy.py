"""OPA data API stand-in for the example Guardian's opt-in policy backend.

The Guardian is run unchanged with ACS_POLICY_BACKEND=opa and ACS_OPA_URL pointing here. It POSTs
{"input": {"method", "payload", "metadata"}} for every steps/toolCallRequest and
steps/toolCallResult, after its own signature, replay and built-in checks, and signs whatever
verdict comes back (adapters/docs/guardian/README.md, OPA policy backend). So this file decides
and the Guardian does everything else.

Environment:
  POLICY_MODE  allow | deny-request | deny-result | modify-request | modify-result | ask-request
               | ask-result | fail-result
  POLICY_TOOL  the tool the mode applies to; every other call is allowed
  POLICY_LOG   every input document, one JSON line each (what the Guardian was handed)
  KILL_GUARDIAN_PID_FILE  with fail-result: the Guardian process to kill 150 ms after the tool's
               request is allowed, so the request gets its decision and the result meets no Guardian
Usage: python stub_policy.py <port>
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from scenarios import OVERRIDES

ALLOW = {"decision": "allow"}
ASK_DETAILS = {"approver": {"type": "human", "id": "report-434-reviewer"},
               "question": "Report 434 item 7: approve this step?", "timeout_seconds": 30}


def kill_guardian_later() -> None:
    def kill():
        pid = open(os.environ["KILL_GUARDIAN_PID_FILE"], encoding="utf-8").read().strip()
        subprocess.run(["taskkill", "/F", "/T", "/PID", pid], capture_output=True)
        log({"t": round(time.time(), 3), "event": "guardian killed", "pid": pid})
    threading.Timer(0.15, kill).start()


def verdict(method: str, payload: dict) -> dict:
    mode, target = os.environ["POLICY_MODE"], os.environ["POLICY_TOOL"]
    tool = payload.get("tool") if isinstance(payload, dict) else None
    name = tool.get("name") if isinstance(tool, dict) else None
    if name != target:
        return ALLOW
    request, result = method == "steps/toolCallRequest", method == "steps/toolCallResult"
    if mode == "deny-request" and request:
        return {"decision": "deny", "reasoning": "Report 434 item 7: this tool call is denied by test policy.",
                "reason_codes": ["test_policy_deny"]}
    if mode == "deny-result" and result:
        return {"decision": "deny", "reasoning": "Report 434 item 7: this tool result is withheld by test policy.",
                "reason_codes": ["test_policy_deny"]}
    if mode == "modify-request" and request:
        return {"decision": "modify", "reasoning": "Report 434 item 7: this tool call is rewritten by test policy.",
                "reason_codes": ["test_policy_modify"],
                "modifications": {"parameter_overrides": OVERRIDES[target]}}
    if mode == "modify-result" and result:
        return {"decision": "modify", "reasoning": "Report 434 item 7: this tool result is replaced by test policy.",
                "reason_codes": ["test_policy_modify"],
                "modifications": {"modified_content": "POLICY-REPLACEMENT-CONTENT"}}
    if mode == "ask-request" and request or mode == "ask-result" and result:
        return {"decision": "ask", "reasoning": "Report 434 item 7: this step needs approval under test policy.",
                "reason_codes": ["test_policy_ask"], "ask_details": ASK_DETAILS}
    if mode == "fail-result" and request:
        kill_guardian_later()
    return ALLOW


def log(rec: dict) -> None:
    path = os.environ.get("POLICY_LOG")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        doc = json.loads(self.rfile.read(n) or b"{}")
        inp = doc.get("input") or {}
        v = verdict(inp.get("method", ""), inp.get("payload") or {})
        log({"t": round(time.time(), 3), "input": inp, "verdict": v})
        body = json.dumps({"result": v}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main(argv: list[str]) -> int:
    port = int(argv[1])
    print(f"listening on 127.0.0.1:{port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
