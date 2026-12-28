"""Recalculate all past-error interval diagnostics and pair score gaps by release."""

import argparse
import gzip
import json
from collections import defaultdict
from datetime import date
from pathlib import Path
from statistics import fmean

from worldbranch.bands import MODELS, RULES, stream

from .evaluate import interval, write_csv


def collect():
    rows = []
    clocks = []

    def add(row):
        if row["day"] >= "2025-01-01":
            rows.append(row)

    for frame in stream(on_score=add):
        if frame["day"] >= "2025-01-01":
            clocks.append(
                {k: frame[k] for k in ("day", "reports", "history_head", "panel", "last_used")}
            )
    if len(rows) != 4845 * len(MODELS) * len(RULES):
        raise ValueError("release calendar changed")

    def measure(group):
        return {
            "n": len(group),
            **{name: fmean(t[name] for t in group) for name in ("covered", "width", "score")},
            "below": sum(t["actual"] < t["lower"] for t in group),
            "above": sum(t["actual"] > t["upper"] for t in group),
            "warmup": sum(t["n"] < 4 and t["rule"] != "raw" for t in group),
        }

    results = {}
    select = {
        ("all", "all"),
        ("quality", "marked"),
        ("quality", "plain"),
        ("quality", "zero"),
        ("exposure", "high"),
        ("exposure", "low"),
        ("year", "2025"),
        ("year", "2026"),
    }
    for model in MODELS:
        results[model] = {}
        grouped = {
            rule: [r for r in rows if r["model"] == model and r["rule"] == rule] for rule in RULES
        }
        for rule, group in grouped.items():
            slices = {
                name: measure(
                    [
                        r
                        for r in group
                        if k == "all" or (r["day"][:4] if k == "year" else r[k]) == name
                    ]
                )
                for k, name in sorted(select)
            }
            differences = defaultdict(list)
            for item, ref in zip(group, grouped["raw"], strict=True):
                if (item["day"], item["state"]) != (ref["day"], ref["state"]):
                    raise ValueError("unpaired")
                differences[date.fromisoformat(item["day"])].append(item["score"] - ref["score"])
            results[model][rule] = {**slices, "loss_minus_raw": interval(differences)}
    return {"models": results, "clocks": clocks, "rows": len(rows), "nominal": 0.8}, rows


def write(out):
    result, rows = collect()
    out.mkdir(exist_ok=True, parents=True)
    with (out / "bands.json").open("x") as f:
        json.dump(result, f, sort_keys=True, indent=2)
        f.write("\n")
    write_csv(out / "bands.csv", rows)
    with (out / "bands.csv.gz").open("xb") as f:
        with gzip.GzipFile(fileobj=f, filename="", mtime=0, mode="wb") as zipped:
            zipped.write((out / "bands.csv").read_bytes())
    for m, series in result["models"].items():
        for rule, v in series.items():
            print(
                m,
                rule,
                [round(v["all"][k], 4) for k in ("covered", "width", "score")],
                "marked",
                [round(v["marked"][k], 4) for k in ("covered", "width", "score")],
                "interval",
                [round(v["loss_minus_raw"][k], 4) for k in ("lower", "upper")],
            )
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    write(p.parse_args().out)
