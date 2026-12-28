"""Build an index of the prequential cases whose action changes under a routing control."""

import argparse
import csv
import gzip
import json
from pathlib import Path

from worldbranch import History, Panel, releases
from worldbranch.archive import WEEK
from worldbranch.geo import STATES
from worldbranch.world import position

CONTROLS = ("local", "older", "half", "shuffle")


def build(scores):
    records = {}
    opener = gzip.open if scores.suffix == ".gz" else open
    with opener(scores, "rt") as stream:
        for r in csv.DictReader(stream):
            if r["method"] not in ("network", *CONTROLS):
                continue
            id = r["day"], r["state"]
            records.setdefault(id, {})[r["method"]] = r
    history = History()
    pending = None
    dates = []
    changes = []
    for r in releases():
        if pending is not None and pending.origin.current.week + WEEK == r.week:
            start = pending.origin.current
            day = start.released.isoformat()
            dates.append(day)
            for s in STATES:
                pair = records.pop((day, s))
                ref = pair["network"]
                labels = [m for m in CONTROLS if pair[m]["reserve"] != ref["reserve"]]
                if not labels:
                    continue
                i = position(s)
                actual = r.prior[i]
                c = pending.contract(s)
                if not all(int(v["actual"]) == actual for v in pair.values()):
                    raise ValueError("outcome mismatch")
                before = float(ref["gain"])
                gains = {k: float(v["gain"]) for k, v in pair.items()}
                if any((v > 1e-9) != bool(int(pair[k]["reserve"])) for k, v in gains.items()):
                    raise ValueError("choice disagrees with saving")
                improvement = c.gain(actual) * (1 if before > 1e-9 else -1)
                if any(
                    abs(float(pair[m]["cost"]) - float(ref["cost"]) - improvement) > 1e-6
                    for m in labels
                ):
                    raise ValueError("counterfactual cost mismatch")
                changes.append(
                    {
                        "day": day,
                        "week": start.week.isoformat(),
                        "state": s,
                        "origin": start.source["url"],
                        "outcome": r.source["url"],
                        "resolved": r.released.isoformat(),
                        "advance": start.advance[i],
                        "flag": ref["flag"],
                        "exposure": ref["group"],
                        "block": c.block,
                        "capacity": c.capacity,
                        "threshold": c.cutoff,
                        "probabilities": {k: float(v["probability"]) for k, v in pair.items()},
                        "gains": gains,
                        "comparisons": labels,
                        "settled": {
                            "actual": actual,
                            "saving_from_switch": improvement,
                            "brier": {k: float(v["brier"]) for k, v in pair.items()},
                        },
                    }
                )
        history.observe(r)
        pending = Panel(history.freeze()) if r.released.year >= 2025 else None
    if records or len(dates) != 95:
        raise ValueError("incomplete historical index")
    return {
        "dates": dates,
        "offices": list(STATES),
        "comparators": list(CONTROLS),
        "count": len(dates) * len(STATES),
        "changes": changes,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("--scores", type=Path, default=Path("results/forecasts.csv.gz"))
    args = p.parse_args()
    data = build(args.scores)
    with args.out.open("x") as f:
        json.dump(data, f, sort_keys=True, separators=(",", ":"))
        f.write("\n")
    print(data["count"], len(data["changes"]))
    for m in CONTROLS:
        applied = [v for v in data["changes"] if m in v["comparisons"]]
        gains = [v["settled"]["saving_from_switch"] for v in applied]
        print(
            m,
            len(gains),
            sum(x > 0 for x in gains),
            sum(x < 0 for x in gains),
            round(sum(gains), 2),
            round(sum(gains) / data["count"], 2),
        )
