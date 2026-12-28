"""Exploratory exact decision screening under bounded transfers, after the main comparison."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from statistics import fmean

from worldbranch import History, Panel, releases
from worldbranch.archive import WEEK
from worldbranch.geo import STATES

from .evaluate import interval


def schedule(panel, budget=738, clock=None):
    from time import process_time

    from worldbranch.budget import integrate, network_shifts

    t = process_time()
    shifts = network_shifts(panel)
    a = process_time()
    result = integrate(panel, budget, shifts=shifts)
    b = process_time()
    offices = result["offices"]
    for i, o in enumerate(offices):
        o["contract"] = panel.contract(o["state"])
        c = o["contract"]
        lo, hi = o["lo"], o["hi"]
        # Only for checking. Do not expose these values to the selection loop.
        full = fmean(c.gain(x + d) for x in panel.local[i] for d in shifts[i])
        if not lo - 1e-7 <= full <= hi + 1e-7:
            raise ArithmeticError("guarantee violated")
        o["loss"] = max(0.0, full) - o["act"] * full
        o["full"] = int(full > 1e-9)
        if o["loss"] > o["bound"] + 1e-7:
            raise ArithmeticError("decision bound violated")
    if clock is not None:
        clock["shifts"] += a - t
        clock["screen"] += b - a
        clock["full_with_postcheck"] += process_time() - b
        t = process_time()
        plain = [
            fmean(c.gain(x + d) for x in panel.local[i] for d in shifts[i])
            for i, c in enumerate(panel.contract(s) for s in STATES)
        ]
        clock["full_only"] += process_time() - t
        if [int(v > 1e-9) for v in plain] != [o["full"] for o in offices]:
            raise ValueError("full evaluation mismatch")

    def inside(i, k, d):
        c = offices[i]["contract"]
        return c.capacity < panel.local[i][k] + d < c.capacity + c.block

    n = len(panel.local[0])
    return {
        "spent": result["spent"],
        "candidates": result["candidates"],
        "offices": offices,
        "interior": sum(
            inside(i, k, d) for i in range(len(offices)) for d in shifts[i] for k in range(n)
        ),
        "called_interior": sum(
            inside(i, k, d)
            for i, o in enumerate(offices)
            for d in shifts[i]
            for k in o["evaluated"]
        ),
    }


def evaluate(clock=None):
    history = History()
    rows = []
    day_counts = defaultdict(lambda: defaultdict(int))
    pending = None
    for r in releases():
        if pending and history.last.week + WEEK == r.week:
            for budget, res in pending.items():
                split = "2024" if history.last.released.year == 2024 else "2025-26"
                for key in ("spent", "candidates", "interior", "called_interior"):
                    day_counts[(split, budget)][key] += res[key]
                for i, item in enumerate(res["offices"]):
                    c = item["contract"]
                    y = r.prior[i]
                    gain = c.gain(y)
                    rows.append(
                        {
                            "day": history.last.released,
                            "year": history.last.released.year,
                            "budget": budget,
                            "state": item["state"],
                            "spent": res["spent"],
                            "interior": res["interior"],
                            "certified": int(item["certified"]),
                            "loss": item["loss"],
                            "bound": item["bound"],
                            "wrong": int(item["act"] != item["full"]),
                            "regret": max(0.0, gain) - item["act"] * gain,
                            "full_diff": (item["full"] - item["act"]) * gain,
                        }
                    )
        history.observe(r)
        pending = None
        if len(history.pairs) == 26:
            p = Panel(history.freeze())
            pending = {b: schedule(p, b, clock if b == 3978 else None) for b in (0, 306, 738, 3978)}
    result = {}
    for split in ["2024", "2025-26"]:
        result[split] = {}
        for budget in (0, 306, 738, 3978):
            subset = [
                r
                for r in rows
                if r["budget"] == budget and (r["year"] == 2024) == (split == "2024")
            ]
            by_day = defaultdict(list)
            for r in subset:
                by_day[r["day"]].append(r["full_diff"])
            result[split][budget] = {
                "n": len(subset),
                "days": len(by_day),
                "totals": dict(day_counts[(split, budget)]),
                "max_spent": max(r["spent"] for r in subset),
                "full_difference": interval(by_day),
                **{
                    key: fmean(r[key] for r in subset)
                    for key in ("spent", "interior", "loss", "bound", "regret")
                },
                **{key: sum(r[key] for r in subset) for key in ("wrong", "certified")},
            }
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("file", type=Path)
    args = ap.parse_args()
    clock = defaultdict(float)
    result = evaluate(clock)
    print("Run times, CPU seconds for 123 origins before scoring", dict(clock))
    with args.file.open("x") as f:
        json.dump(result, f, indent=2)
        f.write("\n")
    print(result)
