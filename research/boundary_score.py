"""Replay the pre-specified network-boundary follow-up using verified response receipts."""

from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict
from math import ceil, fsum
from pathlib import Path
from random import Random
from statistics import fmean

from worldbranch import Contract, History, Panel, releases
from worldbranch.archive import WEEK
from worldbranch.engine import canonical, digest
from worldbranch.geo import STATES
from worldbranch.providers import shifted

from .evaluate import judge, measure, write_csv
from .margins import check, verify_cases, verify_control

METHODS = ("local", "mix", "records", "first", "direct", "padded", "miro")
SUBSETS = ("sensitive", "stable", "2025", "2026")
ALLOCATION = ("sensitive", "stable", "fixed", "margin", "random", "one", "all")


def evidence(prompt):
    """Read exactly the rounded support and contract the forecasters received."""
    whole = [int(x) for x in re.search(r"Local scenarios [^:]+: ([\d ]+)\.", prompt)[1].split()]
    delta = [float(v) for v in re.search(r"possibilities: ([+.\-\d ]+) claims", prompt)[1].split()]
    c, b, price, rush = map(
        int,
        re.search(
            r"Office capacity (\d+), optional block (\d+)\. Each reserved slot costs (\d+) cents, rush costs (\d+) cents",
            prompt,
        ).groups(),
    )
    if len(whole) != 26 or len(delta) != 3:
        raise ValueError("unexpected prompt")
    return Contract(c, b, price, rush), whole, delta


def project(case, r):
    check(case, r)
    verify_control(case, r, r["masked"])
    text = case["prompt"]
    c, local, changes = evidence(text)
    pool_visits = 0
    rng = Random(1701 + int(digest(text)[:16], 16))
    mix, records = [], []
    for v in local:
        for shift in changes:
            mix.append(max(0, v + shift))
            n = max(v, ceil(shift)) if shift >= 0 else v
            p = min(1.0, abs(shift) / n) if n else 0.0
            moved = sum(rng.random() < p for _ in range(n))
            records.append(v + moved if shift >= 0 else v - moved)
            pool_visits += n
    before = int(r["direct"][0]["answer"])
    forecasts = {
        "local": c.forecast(local * 3),
        "mix": c.forecast(mix),
        "records": c.forecast(records),
        "first": shifted(mix, before, c),
    }
    for name, last in [("direct", r["direct"][1]), ("padded", r["masked"]), ("miro", r["miro"][1])]:
        forecasts[name] = shifted(mix, (before + int(last["answer"])) / 2, c)
    return c, forecasts, pool_visits


def verified_lines(log, cases):
    """Use an existing JSONL or the original directory of completed cells."""
    if log.is_file():
        raw = log.read_text().splitlines()
        if len(raw) != len(cases):
            raise ValueError("incomplete transcript")
    else:
        raw = [(log / (x["release"] + "-" + x["state"] + ".json")).read_text() for x in cases]
    entries = {}
    for case, line in zip(cases, raw, strict=True):
        r = json.loads(line)
        check(case, r)
        verify_control(case, r, r["masked"])
        entries[r["release"], r["state"]] = r
    if len(entries) != len(cases):
        raise ValueError("not one row per case")
    return entries


def entries_for(r, arm):
    if arm == "padded":
        return r["direct"][0], r["masked"]
    return r[arm]


def allocation(pairs, scores, transcripts):
    """Compare first-only with selected second estimates. Give each pair one extra call."""
    results = {}
    for arm in ("direct", "padded", "miro"):
        methods = {}
        for policy in ALLOCATION:
            accum = defaultdict(list)
            by_day = defaultdict(list)
            choices = []
            for group in pairs:
                i, j = sorted(group, key=lambda x: x["state"])
                if i["pair"] != j["pair"] or i["release"] != j["release"]:
                    raise ValueError("unpaired observations")
                fixed = i if i["pair"] % 2 == 1 else j
                smaller = min((i, j), key=lambda x: (x["screen_margin"], x["state"]))
                for case in (i, j):
                    k = case["release"], case["state"]
                    weight = {
                        "sensitive": float(case["group"] == "sensitive"),
                        "stable": float(case["group"] == "stable"),
                        "fixed": float(case == fixed),
                        "margin": float(case == smaller),
                        "random": 0.5,
                        "one": 0.0,
                        "all": 1.0,
                    }[policy]
                    if weight == 1:
                        choices.append(k)
                    obs = transcripts[k]
                    a, b = entries_for(obs, arm)
                    for name in ("input_tokens", "decode_steps", "seconds"):
                        accum[name].append(a[name] + weight * b[name])
                    accum["calls"].append(1 + weight)
                    f, p = scores[k]["first"], scores[k][arm]
                    for key in ("regret", "brier", "absolute", "covered", "cost", "saving"):
                        accum[key].append(f[key] + weight * (p[key] - f[key]))
                    by_day[k[0]].append(weight * (p["regret"] - f["regret"]))
                    accum["action_changes"].append(weight * (f["reserve"] != p["reserve"]))
            report = {
                name: (
                    fsum(v)
                    if name
                    in ("input_tokens", "decode_steps", "seconds", "calls", "action_changes")
                    else fmean(v)
                )
                for name, v in accum.items()
            }
            if policy not in ("one", "all") and report["calls"] != len(pairs) * 3:
                raise ValueError("mismatched allocation budgets")
            report["selected"] = choices
            report["day_totals_vs_first"] = {k: fsum(v) for k, v in by_day.items()}
            methods[policy] = report
        contrasts = {}
        left = methods["sensitive"]
        for comp in ("fixed", "random", "stable", "margin"):
            right = methods[comp]
            n = len(scores)
            day = {
                d: v - right["day_totals_vs_first"][d]
                for d, v in left["day_totals_vs_first"].items()
            }
            size = {d: sum(k[0] == d for k in scores) for d in day}
            mean = fsum(day.values()) / n
            if abs(mean - (left["regret"] - right["regret"])) > 1e-8:
                raise ArithmeticError("incorrect pairing")
            contrasts[comp] = {
                "regret_difference": mean,
                "day_totals": day,
                "drop_one": {d: (n * mean - t) / (n - size[d]) for d, t in day.items()},
            }
        results[arm] = {"policies": methods, "sensitive_minus": contrasts}
    return results


def evaluate(log):
    cases = verify_cases()
    records = verified_lines(log, cases)
    by_day = defaultdict(list)
    for case in cases:
        by_day[case["release"]].append(case)
    rows = []
    calls = 0
    scores = {}
    history = History()
    pending = []
    for release in releases():
        for case, week, contract, projections in pending:
            if week + WEEK != release.week:
                raise ValueError("inexact outcome week")
            state = case["state"]
            y = release.prior[STATES.index(state)]
            key = case["release"], state
            cell = {}
            for name, forecast in projections.items():
                r = judge(contract, forecast, y)
                cell[name] = r
                rows.append(
                    {
                        "day": key[0],
                        "state": state,
                        "pair": case["pair"],
                        "group": case["group"],
                        "method": name,
                        **r,
                    }
                )
            scores[key] = cell
        pending = []
        # No pending curve is allowed to see the successor before it is scored.
        history.observe(release)
        for case in by_day[release.released.isoformat()]:
            p = Panel(history.freeze())
            k = case["release"], case["state"]
            c, predictions, n = project(case, records[k])
            if p.id != case["panel"] or c != p.contract(case["state"]):
                raise ValueError("forecast prefix or contract changed")
            pending.append((case, release.week, c, predictions))
            calls += n
    if pending or len(scores) != 46 or len(rows) != len(cases) * len(METHODS):
        raise ValueError("incomplete score file")

    def summarize(selected):
        return {k: measure([r for r in selected if r["method"] == k]) for k in METHODS}

    subsets = {
        label: summarize([r for r in rows if label in (r["group"], r["day"][:4])])
        for label in SUBSETS
    }
    by_action = {}
    for name in METHODS:
        flips = []
        for (day, state), cell in scores.items():
            a, b = cell[name], cell["first"]
            if a["reserve"] != b["reserve"]:
                flips.append([day, state, round(a["regret"] - b["regret"], 2)])
        by_action[name] = {
            "changed": len(flips),
            "helped": sum(t[2] < 0 for t in flips),
            "hurt": sum(t[2] > 0 for t in flips),
            "cases": flips,
        }
    pairs = list(zip(cases[::2], cases[1::2], strict=True))
    gaps = [abs(i["screen_margin"] - j["screen_margin"]) for i, j in pairs]
    agreements = {}
    for arm in ("direct", "padded", "miro"):
        responses = [entries_for(r, arm) for r in records.values()]
        agreements[arm] = sum(int(a["answer"]) == int(b["answer"]) for a, b in responses)
    result = {
        "label": "Exploratory matched cases selected by network disagreement. Historical outcomes.",
        "cases": len(scores),
        "dates": len({k[0] for k in records}),
        "pairs": len(pairs),
        "mean_margin": {
            g: fmean(r["screen_margin"] for r in cases if r["group"] == g) for g in SUBSETS[:2]
        },
        "mean_absolute_gap": fmean(gaps),
        "max_gap": max(gaps),
        "worst_pair": 1 + gaps.index(max(gaps)),
        "agreement": agreements,
        "record_trials": calls,
        "overall": summarize(rows),
        "slices": subsets,
        "changes_from_first": by_action,
        "allocations": allocation(pairs, scores, records),
        "inference": {
            k: fsum(
                r[k]
                for obs in records.values()
                for r in [*obs["direct"], *obs["miro"], obs["masked"]]
            )
            for k in ["input_tokens", "decode_steps", "seconds"]
        },
        "completed_calls": len(records) * 5,
    }
    return result, rows, records


def write(log, out):
    result, rows, records = evaluate(log)
    out.mkdir(exist_ok=True, parents=True)
    for name in ("boundary.csv", "boundary.json", "boundary-calls.jsonl"):
        if (out / name).exists():
            raise FileExistsError(name)
    (out / "boundary.json").write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")
    write_csv(out / "boundary.csv", rows)
    (out / "boundary-calls.jsonl").write_text(
        "".join(canonical(r) + "\n" for r in records.values())
    )
    print("cells, dates, calls", result["cases"], result["dates"], result["completed_calls"])
    for label, r in result["overall"].items():
        print(
            label,
            r["absolute"],
            r["brier"],
            r["regret"],
            result["changes_from_first"][label]["changed"],
        )
    for label, entry in result["allocations"].items():
        print(label, {k: round(r["regret"], 3) for k, r in entry["policies"].items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    write(args.log, args.out)
