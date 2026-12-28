"""Equal-input-token sensitivity and a fully shared, rounded evidence comparison.

The communication arm from the original comparison is reused. In the direct
second prompt only, neutral underscores replace its additional token budget.
"""

import argparse
import csv
import json
import re
from pathlib import Path
from random import Random
from statistics import fmean

from worldbranch.engine import canonical, digest
from worldbranch.providers import shifted
from worldbranch.world import Contract

from .evaluate import judge, measure, write_csv
from .voice_results import check
from .voices import PROFILES, Local, questions


def trials():
    source = Path(__file__).resolve().parents[1] / "results" / "interviews.jsonl"
    for line, case in zip(source.read_text().splitlines(), questions(), strict=True):
        record = json.loads(line)
        check(case, record)
        gap = record["miro"][1]["input_tokens"] - record["direct"][1]["input_tokens"]
        if not 0 <= gap <= 8:
            raise ValueError("unexpected token gap")
        msgs = [
            {"role": "system", "content": PROFILES[1]},
            {
                "role": "user",
                "content": case["prompt"] + "\nPeer forecast unavailable." + " _" * gap,
            },
        ]
        yield case, record, msgs


def collect(model, out):
    out.mkdir(parents=True, exist_ok=True)
    for case, r, msgs in trials():
        path = out / (case["release"] + "-" + case["state"] + ".json")
        if path.exists():
            result = json.loads(path.read_text())
        else:
            model.calls = []
            model(msgs)
            result = model.calls[0]
            if result["input_tokens"] != r["miro"][1]["input_tokens"]:
                raise ValueError([result, r["miro"][1]])
            with path.open("x") as f:
                f.write(canonical(result) + "\n")
        if result["prompt"] != digest(msgs):
            raise ValueError("prompt mismatch")
        print(path.name, result["input_tokens"], result["answer"], flush=True)


def controls(case, r, masked):
    """Parse only the actual text presented to the two simulated reviewers."""
    raw = case["prompt"]
    a = int(re.search(r"liable state (\d+)\.", raw)[1])
    values = [int(x) for x in re.search(r"scenarios: ([\d ]+)\.", raw)[1].split()]
    delta = float(re.search(r"adjustment ([-+.\d]+) claims", raw)[1])
    c, k = map(int, re.search(r"capacity (\d+), optional block (\d+)", raw).groups())
    if len(values) != 26 or a <= 0:
        raise ValueError("check rounded support")
    terms = Contract(c, k, 802, 1203)

    def votes(xs):
        return shifted(values, fmean(int(x["answer"]) for x in xs), terms)

    # Each individual in a pool moves one slot with identical probability.
    # This is a scalar aggregate-shift control. There is no hidden adjacency input.
    rnd = Random(1701 + int(case["panel"][:8], 16) + sum(map(ord, case["state"])))
    moving = []
    decisions = 0
    for v in values:
        candidates = a if delta >= 0 else min(a, v)
        p = abs(delta) / candidates
        if p > 1:
            raise ValueError("aggregate change exceeds the cohort")
        moved = sum(rnd.random() < p for _ in range(candidates))
        decisions += candidates
        moving.append(v + (moved if delta >= 0 else -moved))
    return (
        terms,
        {
            "local": terms.forecast(values),
            "shift": terms.forecast([v + delta for v in values]),
            "independent_agents": terms.forecast(moving),
            "direct": votes(r["direct"]),
            "miro": votes(r["miro"]),
            "padded": votes([r["direct"][0], masked]),
        },
        decisions,
    )


def evaluate(out, saved=None):
    rows = []
    predictions = {}
    allcalls = []
    paid = 0
    source = Path(__file__).resolve().parents[1] / "results"
    original = iter(Path(saved).read_text().splitlines()) if saved else None
    for case, r, msgs in trials():
        k = (case["release"], case["state"])
        path = out / ("-".join(k) + ".json")
        masked = json.loads(next(original)) if original else json.loads(path.read_text())
        if (
            masked["prompt"] != digest(msgs)
            or masked["input_tokens"] != r["miro"][1]["input_tokens"]
        ):
            raise ValueError("token or message mismatch")
        if not masked["answer"].isdigit() or masked["decode_steps"] > 8:
            raise ValueError("invalid output")
        terms, pred, n = controls(case, r, masked)
        paid += n
        predictions[k] = terms, pred
        allcalls.append(masked)
    if len(predictions) != 48:
        raise ValueError("incorrect cell count")
    with (source / "voice-scores.csv").open() as f:
        observed = {(r["day"], r["state"]): int(r["actual"]) for r in csv.DictReader(f)}
    for k, (c, preds) in predictions.items():
        for model, forecast in preds.items():
            rows.append(
                {"day": k[0], "state": k[1], "method": model, **judge(c, forecast, observed[k])}
            )
    direct = [r["direct"][0] for c, r, m in trials()] + allcalls
    summary = {
        "changed_controls": sum(
            int(c["answer"]) != int(r["direct"][1]["answer"])
            for c, (_, r, m) in zip(allcalls, trials())
        ),
        "compute": {
            k: sum(a[k] for a in direct) for k in ["input_tokens", "decode_steps", "seconds"]
        },
        "cells": len(predictions),
        "decisions": paid,
        "methods": {m: measure([r for r in rows if r["method"] == m]) for m in preds},
    }
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / "matched.csv", rows)
    (out / "matched.json").write_text(json.dumps(summary, sort_keys=True, indent=2) + "\n")
    (out / "padding.jsonl").write_text("".join(canonical(call) + "\n" for call in allcalls))
    print(summary["compute"], summary["changed_controls"], paid)
    for m, v in summary["methods"].items():
        print(m, v["brier"], v["absolute"], v["ece"], v["regret"])


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out", type=Path)
    ap.add_argument("--cli", nargs=2, metavar=("BINARY", "WEIGHTS"))
    ap.add_argument("--saved", type=Path)
    args = ap.parse_args()
    if args.cli:
        collect(Local(*args.cli), args.out)
    evaluate(args.out, args.saved)
