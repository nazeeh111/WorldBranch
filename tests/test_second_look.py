"""Independent exact counting check for the exploratory allocation comparison."""

import csv
import json
import unittest
from bisect import bisect_left, bisect_right
from collections import defaultdict
from itertools import combinations, product
from pathlib import Path
from statistics import fmean

ROOT = Path(__file__).resolve().parents[1] / "results"


class AllocatingOpinions(unittest.TestCase):
    def test_recorded_decisions(self):
        raw = json.loads((ROOT / "second-look.json").read_text())
        self.assertEqual(raw["random_schedules"], 28**6)
        for name, arm in raw["arms"].items():
            for policy, row in arm["policies"].items():
                self.assertEqual(row["changed_actions"], 0)
                self.assertAlmostEqual(row["regret"] * 48, 573.43)
                self.assertEqual(row["calls"], {"one": 48, "all": 96}.get(policy, 60))
                if name == "miro":
                    self.assertEqual(row["changed_counts"], 0)
        for k in ("input_tokens", "decode_steps"):
            d = raw["arms"]["direct"]["policies"]
            self.assertEqual(d["interaction"][k], d["rotation"][k])
        self.assertLess(d["interaction"]["brier"], d["rotation"]["brier"])
        self.assertGreater(d["interaction"]["absolute"], d["rotation"]["absolute"])

    def test_cost_matched_schedules(self):
        # Directly list all allocations of the first three and last three dates,
        # then count compatible pairs with a binary search in each cost bin.
        result = json.loads((ROOT / "second-look.json").read_text())
        with (ROOT / "matched.csv").open() as f:
            errors = {
                (r["day"], r["state"], r["method"]): float(r["absolute"]) for r in csv.DictReader(f)
            }
        logs = [json.loads(line) for line in (ROOT / "interviews.jsonl").read_text().splitlines()]
        by_day = defaultdict(list)
        target = [0, 0, 0]
        for r in logs:
            day, s = r["release"], r["state"]
            v = r["direct"][1]
            extra = [
                v["input_tokens"],
                v["decode_steps"],
                errors[day, s, "direct"] - errors[day, s, "first"],
            ]
            by_day[day].append(extra)
            if s in result["selections"][day]["interaction"]:
                target = [x + y for x, y in zip(target, extra)]
        sets = [
            [tuple(x + y for x, y in zip(a, b)) for a, b in combinations(row, 2)]
            for row in by_day.values()
        ]

        def halves(items):
            for z in product(*items):
                yield tuple(sum(v) for v in zip(*z))

        bins = defaultdict(list)
        for a, b, error in halves(sets[:3]):
            bins[a, b].append(error)
        for v in bins.values():
            v.sort()
        n, below, ties, total = 0, 0, 0, 0.0
        sums = {k: sum(v) for k, v in bins.items()}
        for a, b, v in halves(sets[3:]):
            k = (target[0] - a, target[1] - b)
            if k not in bins:
                continue
            vals = bins[k]
            n += len(vals)
            total += sums[k] + len(vals) * v
            start = bisect_left(vals, target[2] - v)
            below += start
            ties += bisect_right(vals, target[2] - v) - start
        x = result["arms"]["direct"]["matched_to_interaction"]
        self.assertEqual(n, x["n"])
        self.assertEqual(n, 10762263)
        self.assertAlmostEqual(x["strictly_lower_mae"], below / n)
        self.assertAlmostEqual(x["tied_mae"], ties / n)
        base = fmean(v for (_, _, k), v in errors.items() if k == "first")
        self.assertAlmostEqual(x["mae"], base + total / (n * 48))
