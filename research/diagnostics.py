"""Secondary diagnostics. Recalculate from public aggregates without altering the locks."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import fmean

from worldbranch import History, Panel, World, analyze, issue, releases
from worldbranch.archive import WEEK
from worldbranch.geo import STATES
from worldbranch.probe import envelope


def run():
    history = History()
    pending = None
    catalog = []
    reversals = []
    for release in releases():
        if pending and release.week == history.last.week + WEEK:
            p, summary = pending
            for i, s in enumerate(STATES):
                outcomes = summary[i]
                c = p.contract(s)
                y = release.prior[i]
                costs = [c.cost(y, g > 1e-9) for g in outcomes["gains"]]
                outcomes.update(
                    delta=costs[0] - costs[1],
                    marked=release.prior_stars[i] > 0,
                    day=history.last.released.isoformat(),
                    state=s,
                    truth=y,
                )
                catalog.append(outcomes)
                if (outcomes["gains"][0] > 0) != (outcomes["gains"][2] > 0):
                    r = analyze(p, s)
                    c = r["challenge"]
                    reversals.append(
                        {
                            "day": outcomes["day"],
                            "state": s,
                            "gains": outcomes["gains"],
                            "threshold": r["checkpoint"]["switch_shift"],
                            "older_plus_cent": issue(
                                p, s, World(graph="acs15", price_cents=803)
                            ).thaw()["forecast"]["gain"],
                            "probe": c["probe"],
                            "source": r["checkpoint"]["origin"]["url"],
                        }
                    )
        pending = None
        history.observe(release)
        if release.released.year >= 2025:
            p = Panel(history.freeze())
            summary = []
            new = p.move()
            old = p.move(World(graph="acs15"))
            for i, s in enumerate(STATES):
                c = p.contract(s)
                local = p.local[i]
                vec = [new[i], 0, old[i], new[i] * 0.5]
                gains = [fmean(c.gain(x + d) for x in local) for d in vec]
                bounds = envelope(p.effects(s), local, c)
                low = min(gains[0], gains[2], gains[3])
                high = max(gains[0], gains[2], gains[3])
                summary.append(
                    {
                        "invariant": bounds["invariant"],
                        "gains": gains,
                        "substantive_flip": low <= 0 < high,
                        "minimax_reserve": max(0, high) > max(0, -low),
                        "advance_marker": bool(release.stars[i]),
                        "max_regret_wait": max(0.0, high),
                        "max_regret_reserve": max(0.0, -low),
                    }
                )
            pending = (p, summary)
    if len(catalog) != 4845:
        raise ValueError("release count changed")

    def average(key, rows=catalog):
        return fmean(r[key] for r in rows)

    def sums(group):
        return {"n": len(group), "difference": average("delta", group)}

    ranked = sorted(catalog, key=lambda r: r["delta"])

    def display(r):
        return [r["day"], r["state"], r["delta"]]

    return {
        "n": len(catalog),
        "invariant": sum(x["invariant"] for x in catalog),
        "substantive_flips": sum(x["substantive_flip"] for x in catalog),
        "reversals": reversals,
        "best": list(map(display, ranked[:5])),
        "worst": list(map(display, ranked[-5:])),
        "without_marked_outcomes": sums([x for x in catalog if not x["marked"]]),
        "marked_outcomes": sums([x for x in catalog if x["marked"]]),
        "nonzero_nonmarked_inputs": sums(
            [
                x
                for x in catalog
                if not x["advance_marker"] and (x["day"], x["state"]) != ("2026-10-01", "ID")
            ]
        ),
        "difference": average("delta"),
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("file", type=Path)
    result = run()
    print(result)
    with ap.parse_args().file.open("x") as f:
        json.dump(result, f, indent=2)
        f.write("\n")
