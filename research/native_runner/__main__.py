"""Generate public question receipts with private per-case process isolation."""

from __future__ import annotations

import argparse
import os
import sqlite3
import subprocess
import time
from pathlib import Path

from . import feed
from .audit import confirm
from .protocol import Budget, append, cases, check_host, direct, encode, lines, sha
from .verify import verify

FAILURES = (
    ValueError,
    TypeError,
    IndexError,
    KeyError,
    OSError,
    SyntaxError,
    sqlite3.Error,
    subprocess.TimeoutExpired,
)


def generate(case, root, runtime):
    import resource

    meter = Budget(root, case["id"])
    question = case["question"]
    checks = dict.fromkeys(("sqlite", "wire", "stopped", "vote", "only_score_changed"), False)
    receipt = {k: v for k, v in case.items() if k != "question"}
    receipt.update(
        question_sha256=sha(question.encode()),
        native=meter.native,
        direct=meter.direct,
        native_status="failed",
        control_status="unavailable",
        control=None,
        reused=0,
        actions={},
        checks=checks,
        errors={},
    )

    def failed(phase, err):
        # The trace may contain tool arguments or a path. Keep only the error class public.
        receipt["errors"][phase] = type(err).__name__
        (meter.path / (phase + ".error")).write_text(str(err)[:1500])

    start = time.monotonic()
    child = resource.getrusage(resource.RUSAGE_CHILDREN)
    edited = None
    try:
        feed.run(case, runtime, meter)
        edited = confirm(case, meter, receipt)
        receipt["native_status"] = "ok" if meter.native[-1]["answer"] is not None else "invalid"
        checks["vote"] = edited is not None
    except FAILURES as e:
        failed("native", e)
    end = resource.getrusage(resource.RUSAGE_CHILDREN)
    receipt["runner_seconds"] = round(time.monotonic() - start, 4)
    receipt["runner_cpu_seconds"] = round(
        end.ru_utime - child.ru_utime + end.ru_stime - child.ru_stime, 4
    )

    for stage in range(3):
        try:
            meter.call("direct", direct(question, stage))
        except FAILURES as e:
            failed("direct" + str(stage + 1), e)
            break
    receipt["direct_status"] = (
        "ok"
        if len(meter.direct) == 3 and all(v["answer"] is not None for v in meter.direct)
        else "failed"
    )
    if edited is not None:
        try:
            meter.call("control", edited)
            checks["only_score_changed"] = True
            receipt["control_status"] = "ok" if meter.control[0]["answer"] is not None else "failed"
        except FAILURES as e:
            failed("control", e)
        if meter.control:
            receipt["reused"] = 2
            receipt["control"] = meter.control[0]
    receipt["calls"] = len(meter.direct) + len(meter.native) + len(meter.control)
    records = lines(meter.path / "meter.jsonl")
    if meter.native + meter.direct + meter.control != records or receipt["calls"] > 7:
        raise RuntimeError("Request accounting mismatch")
    (meter.path / "receipt.json").write_bytes(encode(receipt))
    return receipt


def main():
    import fcntl

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--run", action="store_true", help="allow local model requests")
    parser.add_argument("--limit", type=int, choices=range(1, 25), default=24)
    args = parser.parse_args()
    os.umask(0o077)
    runtime = args.runtime.resolve()
    feed.check_inputs(runtime)
    panel = cases()
    if not args.run:
        print("Verified case and source hashes. No inference requested.")
        return
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=True)
    with (root / "session.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        path = root / "receipts.jsonl"
        done, gross = verify(root)
        for i, case in enumerate(panel[len(done) : args.limit], len(done) + 1):
            check_host()
            started = time.monotonic()
            print(i, case["id"], "starting", flush=True)
            record = generate(case, root, runtime)
            append(path, record)
            gross += record["calls"]
            print(
                i,
                case["id"],
                record["native_status"],
                record["direct_status"],
                record["control_status"],
                "calls",
                gross,
                "seconds",
                round(time.monotonic() - started, 1),
                flush=True,
            )
            if (
                not record["native"]
                or not record["direct"]
                or any(
                    item["reason"] in ("usage_error", "transport_error", "http_error")
                    for item in lines(root / case["id"] / "meter.jsonl")
                )
            ):
                raise SystemExit("Stopped on an unavailable runtime or unverifiable budget")


if __name__ == "__main__":
    main()
