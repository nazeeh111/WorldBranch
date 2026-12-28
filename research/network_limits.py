"""Secondary study of simultaneous margin-preserving edits on the entire test panel."""

import argparse
import json
from pathlib import Path

from worldbranch import History, Panel, World, issue, releases, replay
from worldbranch.archive import WEEK
from worldbranch.geo import STATES
from worldbranch.transport import stress


def run():
    history = History()
    count = 0
    previous = None
    scales = {"relative": 1000, "survey": 10000}
    records = {k: [] for k in scales}
    for r in releases():
        if previous is not None and previous.origin.current.week + WEEK == r.week:
            day = previous.origin.current.released.isoformat()
            for state in STATES:
                count += 1
                for scale, cap in scales.items():
                    result = stress(previous, state, scale=scale, ceiling=cap)
                    if not result["reversal"]:
                        continue
                    before = issue(previous, state)
                    after = issue(previous, state, World.read(result["world"]))
                    if before.thaw()["forecast"]["action"] == after.thaw()["forecast"]["action"]:
                        raise ArithmeticError("unstable branch")
                    matched = replay(after)
                    if abs(matched["gain"] - result["gain_after"]) > 1e-6:
                        raise ArithmeticError("cash flows differ")
                    records[scale].append(
                        {
                            "date": day,
                            "before": before.id,
                            "after": after.id,
                            "paired_trace": matched["trace"]["id"],
                            **result,
                        }
                    )
            if count % 510 == 0:
                print(day, count, {k: len(v) for k, v in records.items()}, flush=True)
        history.observe(r)
        previous = Panel(history.freeze()) if r.released.year >= 2025 else None
    if count != 4845:
        raise ValueError("historical panel changed")
    for values in records.values():
        values.sort(key=lambda r: (r["level"], r["date"], r["state"]))
    return {
        "n": count,
        "label": "Separate perturbation for each case. No joint probability attached.",
        "levels": {
            s: {
                str(n): sum(r["level"] <= n for r in records[s])
                for n in [cap // 10, cap // 4, cap // 2, cap]
            }
            for s, cap in scales.items()
        },
        "examples": records,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("file", type=Path)
    data = run()
    with parser.parse_args().file.open("x") as f:
        json.dump(data, f, sort_keys=True, separators=(",", ":"))
        f.write("\n")
    print(data["levels"])
