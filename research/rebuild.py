"""Offline full reproduction. Regenerate every numeric study from the public ledger and model receipts."""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

from worldbranch import as_of, cycle, issue, replay
from worldbranch.geo import DATA
from worldbranch.portable import build, inline
from worldbranch.receipts import inspect_open

from . import (
    assemble,
    boundary_score,
    calibration,
    diagnostics,
    evaluate,
    matched,
    network_limits,
    pooling,
    rewire,
    screen,
    second_look,
    switches,
    voice_results,
)

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"


def same(actual, expected, label):
    if actual != expected:
        raise AssertionError(f"{label} differs from the public artifact")
    print("OK", label, flush=True)


def run(out):
    out.mkdir(parents=True, exist_ok=False)
    x = issue(as_of("2026-07-02T12:30:00Z"), "WA")
    twin = replay(x)
    receipt = cycle("2026-07-02", "WA", path=out / "cycle.sqlite")
    same(receipt["forecast_id"], x.id, "forecast")
    same(receipt["order"], ["issue", "score", "ingest"], "ordering")
    same(receipt["settlement"]["result"]["observed"], 5671, "settlement")
    a, b = twin["trace"]["branches"].values()
    same([(r["week"], r["demand"]) for r in a], [(r["week"], r["demand"]) for r in b], "shocks")
    (out / "branches.json").write_text(json.dumps(twin, indent=2))
    print("Open cohort", inspect_open(RESULTS / "open-2026-12-23.jsonl"))
    evaluate.study(out)
    same((out / "study.json").read_bytes(), (DATA / "study.json").read_bytes(), "summary")
    same(
        (out / "chronology.csv").read_bytes(),
        (RESULTS / "chronology.csv").read_bytes(),
        "chronology",
    )
    for stem in ("forecasts", "allocation"):
        with gzip.open(RESULTS / (stem + ".csv.gz")) as f:
            same((out / (stem + ".csv")).read_bytes(), f.read(), stem)
    for stem, fn in (
        ("screening", screen.evaluate),
        ("diagnostics", diagnostics.run),
        ("rewiring", rewire.run),
        ("network-limits", network_limits.run),
        ("pooling", pooling.run),
    ):
        data = fn()
        (out / (stem + ".json")).write_text(json.dumps(data, indent=2) + "\n")
        same(
            json.loads(json.dumps(data)), json.loads((RESULTS / (stem + ".json")).read_text()), stem
        )
    same(
        switches.build(out / "forecasts.csv"),
        json.loads((DATA / "switches.json").read_text()),
        "historical switches",
    )
    calibration.write(out)
    same(
        (out / "bands.json").read_bytes(), (RESULTS / "bands.json").read_bytes(), "past-error bands"
    )
    with gzip.open(RESULTS / "bands.csv.gz") as f:
        same((out / "bands.csv").read_bytes(), f.read(), "interval scores")
    inputs = out / "recorded"
    inputs.mkdir()
    for line in (RESULTS / "interviews.jsonl").read_text().splitlines():
        r = json.loads(line)
        (inputs / (r["release"] + "-" + r["state"] + ".json")).write_text(line + "\n")
    voice_results.evaluate(inputs, out / "forecasts.csv", out)
    matched.evaluate(out, RESULTS / "padding.jsonl")
    second_look.write(out / "second-look.json", out)
    boundary_score.write(RESULTS / "boundary-calls.jsonl", out)
    for name in (
        "voice-scores.csv",
        "interviews.jsonl",
        "voice-study.json",
        "matched.json",
        "padding.jsonl",
        "matched.csv",
        "second-look.json",
        "boundary.json",
        "boundary.csv",
        "boundary-calls.jsonl",
    ):
        same((out / name).read_bytes(), (RESULTS / name).read_bytes(), name)
    same(
        assemble.assemble(out), json.loads((DATA / "comparisons.json").read_text()), "studio tables"
    )
    same(inline(build()), (ROOT / "output" / "casebook.html").read_text(), "offline casebook")
    print("Replay complete. Compute times are observations, excluded from byte comparisons.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("directory", type=Path, help="new output directory")
    run(ap.parse_args().directory)
