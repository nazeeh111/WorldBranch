"""Search all scored 2025–26 origins. Determine the witness before seeing a later report."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from worldbranch import History, Panel, releases
from worldbranch.archive import WEEK
from worldbranch.geo import STATES
from worldbranch.rewire import exchange, replay_exchange


def run():
    rows = []
    history = History()
    pending = []
    n = 0
    for report in releases():
        if (
            history.last
            and history.last.released.year >= 2025
            and report.week == history.last.week + WEEK
        ):
            rows.extend(pending)
            n += len(STATES)
        history.observe(report)
        pending = []
        if report.released.year < 2025:
            continue
        p = Panel(history.freeze())
        net = p.move()
        for state, d in zip(STATES, net):
            witness = exchange(p, state, net=d)
            if witness:
                replay = replay_exchange(p, witness)
                if abs(replay["gain"] - witness["gain_after"]) > 1.0e-6 or (
                    (witness["one_less_gain"] > 1e-9) == (witness["gain_after"] > 1e-9)
                ):
                    raise ValueError("exchange did not reproduce")
                pending.append({"date": report.released.isoformat(), **witness})
    rows.sort(key=lambda r: r["max_relative_edit"])
    return {
        "n": n,
        "count": len(rows),
        "limits": {
            str(rate): sum(w["max_relative_edit"] <= rate for w in rows)
            for rate in (0.01, 0.05, 0.1, 0.25, 0.5, 0.99)
        },
        "examples": rows,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    args = ap.parse_args()
    result = run()
    with args.out.open("x") as f:
        json.dump(result, f, indent=2)
        f.write("\n")
    print(result["count"], result["limits"], result["examples"][:3])
