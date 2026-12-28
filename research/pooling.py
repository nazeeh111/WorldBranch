"""Explore service exchange independently of forecast routing. Evaluate conditional cost only."""

import argparse
import json
from pathlib import Path
from statistics import fmean

from worldbranch import History, Panel, releases
from worldbranch.archive import WEEK
from worldbranch.geo import STATES
from worldbranch.pool import demand, margins, routes


def run():
    history = History()
    pending = None
    rows = []
    networks = ("none", "acs20", "acs15", "shuffle")
    for r in releases():
        if pending and history.last.week + WEEK == r.week:
            estimates, c = pending
            simulated = margins(c, r.prior, routes("acs20", 1701))
            for i, s in enumerate(STATES):
                gains = {g: estimates[g][i] for g in networks}
                rows.append(
                    {
                        "date": history.last.released.isoformat(),
                        "state": s,
                        "private": gains,
                        "conditional_gain_on_report": simulated[i],
                    }
                )
        pending = None
        history.observe(r)
        if r.released.year >= 2025:
            p = Panel(history.freeze())
            c = [p.contract(s) for s in STATES]
            loads = demand(p)
            predictions = {}
            for graph in networks:
                edge_order = routes(graph, 1701)
                predictions[graph] = list(
                    map(fmean, zip(*(margins(c, y, edge_order) for y in loads)))
                )
            pending = predictions, c

    def action(row, name):
        return int(row["private"][name] > 1e-9)

    switches = [r for r in rows if action(r, "none") != action(r, "acs20")]
    if any(action(r, "none") == 0 for r in switches):
        raise ValueError("optional borrowing should not encourage buying")
    switches.sort(key=lambda r: -min(abs(r["private"]["none"]), abs(r["private"]["acs20"])))
    return {
        "label": "Conditional unilateral costs only. No observed trades.",
        "n": len(rows),
        "counts": {k: sum(action(r, k) != action(r, "acs20") for r in rows) for k in networks},
        "after_switch": {
            "helped": sum(r["conditional_gain_on_report"] < -1e-9 for r in switches),
            "hurt": sum(r["conditional_gain_on_report"] > 1e-9 for r in switches),
        },
        # At every switch the new decision is wait. Its loss minus reserving is g.
        "drop_one": {
            d: fmean(
                r["conditional_gain_on_report"] if action(r, "none") != action(r, "acs20") else 0.0
                for r in rows
                if r["date"] != d
            )
            for d in sorted({r["date"] for r in rows})
        },
        "service_regret": {
            k: fmean(
                max(0.0, r["conditional_gain_on_report"])
                - action(r, k) * r["conditional_gain_on_report"]
                for r in rows
            )
            for k in networks
        },
        "changes": switches,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("file", type=Path)
    args = ap.parse_args()
    result = run()
    with args.file.open("x") as f:
        json.dump(result, f, indent=2)
        f.write("\n")
    print(result["counts"], result["service_regret"], result["changes"][:3])
