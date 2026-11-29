"""A Guardian that fails in one chosen way on one step, for the decision-failure classes a killed
Guardian does not produce.

Built like defer_guardian.py on the adapters' own test Guardian, acs.testing.harness.ProgrammableGuardian,
from the same ACS checkout, with this report's key. It allows every step, except the tool under test at
one gate (FAULT_GATE, request | result), where it answers with FAULT:

  timeout    a valid, signed allow, sent after FAULT_DELAY_S seconds (default 6), past the 2000 ms
             default_ms its ServerHello negotiates (timeout_config, §4)
  badsig     a signed allow whose reasoning is changed after signing, so its signature no longer matches
  malformed  a signed result whose decision is not one of the five ("maybe")
  error      a signed JSON-RPC error (-32603, "Internal error") instead of a result

Its ServerHello declares on_decision_failure: deny, as the example Guardian's does. Every request and the
answer given are logged to LOG, one JSON line each, in the same shape as defer_guardian.py.

Environment: ACS_SRC, HMAC_KEY_FILE, KEY_ID, PORT, FAULT, FAULT_GATE, FAULT_TOOL, FAULT_DELAY_S, LOG.
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time

sys.path.insert(0, os.environ["ACS_SRC"])
from acs.testing import harness  # noqa: E402
from acs.testing.harness import ProgrammableGuardian  # noqa: E402

FAULT = os.environ["FAULT"]
GATE_METHOD = {"request": "steps/toolCallRequest", "result": "steps/toolCallResult"}[os.environ["FAULT_GATE"]]
DELAY_S = float(os.environ.get("FAULT_DELAY_S", "6"))
_tamper = threading.local()


def log(rec: dict) -> None:
    with open(os.environ["LOG"], "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


_sign = harness.client.sign_envelope


def sign_then_tamper(envelope: dict, **kw):
    """Signs as usual; for the faulted step, then changes a signed field."""
    out = _sign(envelope, **kw)
    if getattr(_tamper, "on", False) and isinstance(envelope.get("result"), dict):
        envelope["result"]["reasoning"] = "Report 434 item 7: changed after signing."
        _tamper.on = False
    return out


harness.client.sign_envelope = sign_then_tamper


def main() -> int:
    secret = open(os.environ["HMAC_KEY_FILE"], encoding="utf-8").read().strip()
    g = ProgrammableGuardian(hmac_secret=secret, port=int(os.environ["PORT"]), threaded=True,
                             key_id=os.environ["KEY_ID"])
    hello = g.handlers["handshake/hello"]

    def handshake(req: dict) -> dict:
        return {**hello(req), "on_decision_failure": "deny", "timeout_config": {"default_ms": 2000}}

    def step(req: dict) -> dict:
        payload = req["params"].get("payload") or {}
        name = (payload.get("tool") or {}).get("name")
        result = {"type": "final", "acs_version": "0.1.0", "request_id": req["params"]["request_id"],
                  "decision": "allow", "chain_hash": "0" * 64}
        faulted = req.get("method") == GATE_METHOD and name == os.environ["FAULT_TOOL"]
        # Logged before any delay, so a run that ends during the delay still records the step.
        log({"t": round(time.time(), 3), "method": req.get("method"), "tool": name,
             "payload": payload, "decision": FAULT if faulted else "allow"})
        if faulted:
            if FAULT == "timeout":
                time.sleep(DELAY_S)
            elif FAULT == "badsig":
                result["reasoning"] = "Report 434 item 7: signed as allow."
                _tamper.on = True
            elif FAULT == "malformed":
                result["decision"] = "maybe"
            elif FAULT == "error":
                result = {"code": -32603, "message": "Internal error"}
        return result

    g.handlers["handshake/hello"] = handshake
    g.handlers["__default__"] = step
    g.start()
    print(f"ACS_GUARDIAN_LISTENING port={g.port}", flush=True)
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    sys.exit(main())
