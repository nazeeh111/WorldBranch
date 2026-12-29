"""Recheck the private local receipts. No model, imports of upstream code or network required."""

from __future__ import annotations

import argparse
import json
from math import isfinite
from pathlib import Path
from types import SimpleNamespace

from .audit import confirm
from .protocol import (
    CAPS,
    LIMIT,
    MAX_REQUESTS,
    cases,
    classify,
    direct,
    encode,
    lines,
    request,
    sha,
)


def require(ok):
    if not ok:
        raise ValueError("Receipt, ledger and diagnostic files disagree")


def verify_case(root, case, receipt):
    folder = root / case["id"]
    require((folder / "receipt.json").read_bytes() == encode(receipt))
    require(receipt["question_sha256"] == sha(case["question"].encode()))
    require(all(receipt[k] == v for k, v in case.items() if k != "question"))
    require(receipt["native_status"] in ("ok", "invalid", "failed"))
    require(receipt["direct_status"] in ("ok", "failed"))
    require(receipt["control_status"] in ("ok", "unavailable", "failed"))
    for clock in ("runner_seconds", "runner_cpu_seconds"):
        value = receipt[clock]
        require(type(value) in (float, int) and isfinite(value) and value >= 0)
    native = receipt["native"]
    if receipt["native_status"] in ("ok", "invalid"):
        state = {"checks": {}}
        edit = confirm(case, SimpleNamespace(path=folder, native=native), state)
        require(state["actions"] == receipt["actions"])
        require(all(receipt["checks"].get(k) == v for k, v in state["checks"].items()))
        require((native[-1]["answer"] is not None) == (receipt["native_status"] == "ok"))
    else:
        require("native" in receipt["errors"])
        edit = None
    control = receipt["control"]
    require(receipt["checks"]["vote"] == (edit is not None))
    require(receipt["reused"] == (2 if control else 0))
    require(
        receipt["checks"]["only_score_changed"]
        is (control is not None and "control" not in receipt["errors"])
    )
    require((control is None) or edit is not None)
    require((receipt["control_status"] == "unavailable") == (edit is None))
    require((receipt["control_status"] == "ok") == bool(control and control["answer"] is not None))
    direct_arm = receipt["direct"]
    require(
        (receipt["direct_status"] == "ok")
        == (len(direct_arm) == 3 and all(c["answer"] is not None for c in direct_arm))
    )
    calls = native + direct_arm + ([control] if control else [])
    require(len(calls) == receipt["calls"] <= 7 and lines(folder / "meter.jsonl") == calls)
    charges = []
    for arm, allowed in (
        (native, ("action", "action", "interview")),
        (direct_arm, ("direct",) * 3),
        ([control] if control else [], ("control",)),
    ):
        require(tuple(c["phase"] for c in arm) == allowed[: len(arm)])
        for i, c in enumerate(arm):
            phase = c["phase"]
            slot = f"{phase}-{i + 1}"
            cap = 16 if phase == "control" else CAPS[i]
            require(isfinite(c["seconds"]) and c["seconds"] >= 0)
            body = (folder / (slot + ".request")).read_bytes()
            obj = json.loads(body)
            expected = (
                direct(case["question"], i)
                if phase == "direct"
                else edit
                if phase == "control"
                else request(obj, cap, phase == "interview")
            )
            require(encode(expected) == body and len(body) == c["body_bytes"] <= LIMIT)
            require(c["max_tokens"] == cap and sha(body) == c["request_sha256"])
            require(sha(encode(obj["messages"])) == c["messages_sha256"])
            if phase == "action":
                require(
                    bool(obj.get("tools"))
                    and any(case["question"] in (m.get("content") or "") for m in obj["messages"])
                )
            response = folder / (slot + ".response")
            if response.exists():
                raw = response.read_bytes()
                require(sha(raw) == c["response_sha256"])
                if c["reason"] not in ("failed", "http_error", "usage_error"):
                    point, reason, usage = classify(raw)
                    require(
                        c["reason"] == reason
                        and c["answer"] == (point if phase != "action" else None)
                    )
                    require(c["output_tokens"] == usage.get("completion_tokens") <= cap)
                    require(c["input_tokens"] == usage.get("prompt_tokens"))
            else:
                require(c["response_sha256"] is None and c["answer"] is None)
            charges.append({"case": case["id"], "slot": slot, "request": sha(body)})
    return charges


def verify(root):
    root = root.resolve()
    records = lines(root / "receipts.jsonl")
    panel = cases()
    require(len(records) <= len(panel))
    charges = []
    for case, row in zip(panel, records):
        charges.extend(verify_case(root, case, row))
    require(len(charges) <= MAX_REQUESTS)
    numbered = [{**row, "number": i} for i, row in enumerate(charges, 1)]
    require(numbered == lines(root / "charges.jsonl"))
    return records, len(charges)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    rows, n = verify(parser.parse_args().output)
    print(f"Verified {len(rows)} receipts and {n} requests.")
