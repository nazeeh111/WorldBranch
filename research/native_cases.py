"""Choose a compact retrospective native-runner panel from the public release prefixes.

Each date contributes the nearest decision to break-even in each workplace
mobility group, excluding all office-week interviews from the earlier runs.
No outcomes, actual decisions or private actor history enter the prompt.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import fmean

from worldbranch import History, Panel, World, releases
from worldbranch.engine import canonical
from worldbranch.geo import STATES
from worldbranch.world import routing

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "results" / "native-cases.jsonl"
PROFILES = (
    "You estimate state filing counts. Use revision history.",
    "You check workforce forecasts. Weigh cross-border work.",
    "You estimate a central filing count for a workforce office. Consider all the supplied scenarios.",
)


def excluded():
    previous = set()
    for name in ("interviews", "boundary-cases"):
        for line in (ROOT / "results" / (name + ".jsonl")).read_text().splitlines():
            item = json.loads(line)
            previous.add((item["release"], item["state"]))
    return previous


def evidence(panel, index, shifts):
    raw = panel.advance[index]
    state = STATES[index]
    c = panel.contract(state)
    counts = [round(x) for x in panel.local[index]]
    adjustments = [round(row[index], 1) for row in shifts]
    description = (
        "prior revisions scaled to the advance"
        if raw
        else "historical counts because the latest advance was zero"
    )
    prompt = (
        f"Estimate {state} initial unemployment claims by residence in the next report, same week. "
        f"Advance by liable state {raw}. Local scenarios from {description}: "
        + " ".join(map(str, counts))
        + ". Add one cross-border adjustment to every scenario, giving equal weight to these three possibilities: "
        + " ".join(f"{v:+.1f}" for v in adjustments)
        + " claims. "
        f"Office capacity {c.capacity}, optional block {c.block}. "
        "Each reserved slot costs 802 cents, rush costs 1203 cents. "
        "Give your best revised count as one integer only. /no_think"
    )
    return c, counts, adjustments, prompt


def selected():
    prior = excluded()
    history = History()
    seen = set()
    for release in releases("2026-12-23"):
        history.observe(release)
        d = release.released
        if d.year != 2026 or d.month in seen:
            continue
        seen.add(d.month)
        day = d.isoformat()
        p = Panel(history.freeze())
        shifts = [p.move(w) for w in (World(), World(graph="acs15"), World(strength=0.5))]
        for label in ("high", "low"):
            group = {}
            for i, s in enumerate(STATES):
                if (day, s) in prior or (1 - routing()[i][i] > 0.05) != (label == "high"):
                    continue
                terms, loads, additions, prompt = evidence(p, i, shifts)
                # The displayed evidence is rounded, so screen on those same values.
                gains = [terms.gain(max(0, x + v)) for x in loads for v in additions]
                group[s] = (abs(fmean(gains)) / terms.block, terms, loads, additions, prompt)
            state = min(group, key=lambda s: (group[s][0], s))
            _, terms, loads, additions, prompt = group[state]
            task = {
                "id": day + "-" + state,
                "day": day,
                "state": state,
                "panel": p.id,
                "label": label,
                "question": prompt,
            }
            yield task, terms, loads, additions


def material():
    cases = [v[0] for v in selected()]
    if len(cases) != 24 or len({v["id"] for v in cases}) != 24:
        raise ValueError("expected two distinct records in each of twelve months")
    return "".join(canonical(v) + "\n" for v in cases)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    data = material()
    if args.out:
        with args.out.open("x", encoding="utf8", newline="") as f:
            f.write(data)
    elif CASES.read_text() != data:
        raise ValueError("the planned cases no longer match the evidence")
    print("Reconstructed", len(data.splitlines()), "native-runner prompts.")
