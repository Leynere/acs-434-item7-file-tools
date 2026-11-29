"""A Guardian that answers DEFER, for the cases the example Guardian cannot produce.

The example Guardian's OPA backend accepts allow, deny, modify and ask only, so the DEFER cases use
the adapters' own programmable test Guardian, acs.testing.harness.ProgrammableGuardian, from the
same ACS checkout. It verifies and signs with this report's HMAC key like the example Guardian, and
answers every step with allow, except the tool under test, which gets a schema-valid DEFER at one gate.
Its ServerHello declares on_decision_failure: deny, as the example Guardian's does.

Environment: ACS_SRC (the checkout's adapters/src), HMAC_KEY_FILE, KEY_ID, PORT, DEFER_GATE
(request | result), DEFER_TOOL, LOG (every request and response, one JSON line each).
"""
from __future__ import annotations

import json
import os
import sys
import time

sys.path.insert(0, os.environ["ACS_SRC"])
from acs.testing.harness import ProgrammableGuardian  # noqa: E402

GATE_METHOD = {"request": "steps/toolCallRequest", "result": "steps/toolCallResult"}[os.environ["DEFER_GATE"]]


def log(rec: dict) -> None:
    with open(os.environ["LOG"], "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def main() -> int:
    secret = open(os.environ["HMAC_KEY_FILE"], encoding="utf-8").read().strip()
    g = ProgrammableGuardian(hmac_secret=secret, port=int(os.environ["PORT"]), threaded=True,
                             key_id=os.environ["KEY_ID"])
    hello = g.handlers["handshake/hello"]

    def handshake(req: dict) -> dict:
        return {**hello(req), "on_decision_failure": "deny"}

    def step(req: dict) -> dict:
        payload = req["params"].get("payload") or {}
        name = (payload.get("tool") or {}).get("name")
        result = {"type": "final", "acs_version": "0.1.0", "request_id": req["params"]["request_id"],
                  "decision": "allow", "chain_hash": "0" * 64}
        if req.get("method") == GATE_METHOD and name == os.environ["DEFER_TOOL"]:
            result |= {"decision": "defer",
                       "reasoning": "Report 434 item 7: this step is deferred by test policy.",
                       "reason_codes": ["test_policy_defer"],
                       "defer_details": {"reason": "pending_dependency", "resolution_method": "human_approval",
                                         "resolution_timeout_ms": 30000, "timeout_decision": "deny"}}
        log({"t": round(time.time(), 3), "method": req.get("method"), "tool": name,
             "payload": payload, "decision": result["decision"]})
        return result

    g.handlers["handshake/hello"] = handshake
    g.handlers["__default__"] = step
    g.start()
    print(f"ACS_GUARDIAN_LISTENING port={g.port}", flush=True)
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    sys.exit(main())
