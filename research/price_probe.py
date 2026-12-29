"""Paired final-request intervention, after the standalone feed study was closed.

Supply the private original generation directory to verify or run. No model
calls take place by default. A received or interrupted request is never redone.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from random import Random

from .native_runner.protocol import (
    LIMIT,
    Budget,
    append,
    cases,
    check_host,
    classify,
    direct,
    encode,
    lines,
    request,
    sha,
)
from .native_runner.verify import verify as check_generation

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "results/native-receipts.jsonl"
MAX_COST = 138
TERMS = "Each reserved slot costs 802 cents, rush costs 1203 cents. "
REPRICE = "Each reserved slot costs 998 cents, rush costs 1497 cents. "
VARIANTS = {"replay": TERMS, "scaled": REPRICE, "blind": ""}
CONTEXTS = {"native": "interview-3", "direct": "direct-3"}


def schedule(rows):
    rng = Random(1701)
    for c, r in zip(cases(), rows, strict=True):
        if r["id"] != c["id"] or sha(c["question"].encode()) != r["question_sha256"]:
            raise ValueError("case mismatch")
        if r["direct_status"] != "ok" or r["native_status"] != "ok":
            continue
        jobs = [(c, r, a, k) for a in CONTEXTS for k in VARIANTS]
        rng.shuffle(jobs)
        yield from jobs


def edit(original, question, arm, variant):
    """Replace full questions only. Raw body must differ only in the designated sentence."""
    copies = 1 if arm == "direct" else 2
    if question.count(TERMS) != 1 or original.count(TERMS.encode()) != copies:
        raise ValueError("unexpected number of mentions of the price")
    data = json.loads(original)
    if request(data, 16, True) != data or data.get("tools"):
        raise ValueError("expected a fixed numeric question")
    if arm == "direct" and data != direct(question, 2):
        raise ValueError("wrong direct comparison")
    replacement = VARIANTS[variant]
    edited = question.replace(TERMS, replacement)
    total = 0
    for turn in data["messages"]:
        content = turn.get("content") or ""
        if question in content:
            if turn["role"] != "user":
                raise ValueError("price outside the user prompt")
            total += content.count(question)
            turn["content"] = content.replace(question, edited)
    if total != copies or encode(data) != original.replace(TERMS.encode(), replacement.encode()):
        raise ValueError("intervention changed other history")
    if len(encode(data)) > LIMIT:
        raise ValueError("body outside frozen allowance")
    return data


def jobs(source):
    rows, _ = check_generation(source)
    if len(rows) != 24:
        raise ValueError("use a complete generation")
    tasks = []
    for c, r, arm, variant in schedule(rows):
        original = (source / c["id"] / (CONTEXTS[arm] + ".request")).read_bytes()
        if sha(original) != r[arm][2]["request_sha256"]:
            raise ValueError("original call mismatch")
        edited = edit(original, c["question"], arm, variant)
        name = "-".join((c["id"], arm, variant))
        tasks.append(
            (
                name,
                {"id": c["id"], "arm": arm, "variant": variant, "source_sha256": sha(original)},
                edited,
            )
        )
    if len(tasks) > MAX_COST:
        raise ValueError("experiment exceeds allowance")
    return tasks


def audit(tasks, root):
    receipts = lines(root / "receipts.jsonl")
    charges = lines(root / "charges.jsonl")
    if len(receipts) != len(charges) or len(receipts) > len(tasks):
        raise ValueError("unmatched charges, never retry an interrupted request")
    for j, (r, charge) in enumerate(zip(receipts, charges, strict=True)):
        name, tag, data = tasks[j]
        d = root / name
        c = r["call"]
        sent = encode(data)
        if r != {**tag, "call": c} or lines(d / "meter.jsonl") != [c]:
            raise ValueError("case identity changed")
        if (d / "control-1.request").read_bytes() != sent or charge != {
            "case": name,
            "slot": "control-1",
            "request": sha(sent),
            "number": j + 1,
        }:
            raise ValueError("diagnostic ledger mismatch")
        if (
            c["request_sha256"] != sha(sent)
            or c["messages_sha256"] != sha(encode(data["messages"]))
            or c["body_bytes"] != len(sent)
        ):
            raise ValueError("altered diagnostic request")
        response = d / "control-1.response"
        if response.exists():
            body = response.read_bytes()
            point, reason, usage = classify(body)
            if (c["answer"], c["reason"], c["response_sha256"]) != (point, reason, sha(body)):
                raise ValueError("altered diagnostic reply")
            if (
                c["input_tokens"] != usage["prompt_tokens"]
                or c["output_tokens"] != usage["completion_tokens"]
                or not 0 <= c["output_tokens"] <= 16
            ):
                raise ValueError("wrong token counts")
        elif c["answer"] is not None or c["response_sha256"] is not None:
            raise ValueError("missing reply")
    return len(receipts)


def main():
    import fcntl

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--run", action="store_true", help="permit the fixed local inference budget")
    p.add_argument("--limit", type=int, default=MAX_COST)
    a = p.parse_args()
    os.umask(0o077)
    tasks = jobs(a.source.resolve())
    root = a.out.resolve()
    if not a.run:
        print(
            "Checked",
            len(tasks),
            "planned requests and",
            audit(tasks, root),
            "recorded calls. No new requests.",
        )
        return
    if a.limit < 1 or a.limit > MAX_COST:
        raise ValueError("invalid limit")
    root.mkdir(exist_ok=True, parents=True)
    with (root / "session.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        n = audit(tasks, root)
        for i, (name, tag, data) in enumerate(tasks[n : a.limit], n + 1):
            if i == n + 1 or (i - 1) % 6 == 0:
                check_host()
            meter = Budget(root, name)
            try:
                meter.call("control", data)
            finally:
                if meter.control:
                    append(root / "receipts.jsonl", {**tag, "call": meter.control[0]})
            if i % 6 == 0 or i == a.limit:
                print(i, "requests recorded", flush=True)
        print("Verified", audit(tasks, root), "total requests")


if __name__ == "__main__":
    main()
