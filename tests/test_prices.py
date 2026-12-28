"""Check price intervals against direct settlement at new offers and the local solver."""

from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from random import Random

from worldbranch.council import council
from worldbranch.market import example
from worldbranch.server import STATIC


def draws():
    yield example(), 15
    rng = Random(3021)
    for count in (2, 3, 4, 5, 8):
        for percent in (1, 50, 100):
            s = example()
            s["slot_cents"] = rng.randint(1, 1203)
            offices = s["agents"] = [
                {"name": f"Office{j}", "capacity": 2 * j + 1, "rush_cents": rng.randint(501, 1203)}
                for j in range(count)
            ]
            s["buyer"] = offices[-1]["name"]
            s["scenarios"] = s["scenarios"][:7]
            for row in s["scenarios"]:
                row["load"] = [rng.randint(0, 2 * a["capacity"]) for a in offices]
                row["weight"] = rng.randint(1, 100)
            s["links"] = [
                {
                    "seller": a["name"],
                    "customer": b["name"],
                    "units": rng.randint(0, 15),
                    "price_cents": rng.randint(251, 500),
                    "cost_cents": rng.randint(0, 250),
                }
                for a in offices
                for b in offices
                if a != b and rng.random() < 0.55
            ]
            yield s, percent


class Prices(unittest.TestCase):
    def test_gaps(self):
        market = council(price_cents=775)
        linked = market["linked"]["profiles"]
        self.assertEqual(
            linked[0]["price_ranges"],
            {"nash": [796, 100000], "cheapest": [753, 100000], "both": [796, 100000]},
        )
        self.assertEqual(
            linked[16]["price_ranges"],
            {"nash": [1, 795], "cheapest": [1, 752], "both": [1, 752]},
        )
        self.assertTrue(all(not r["price_ranges"]["both"] for r in linked[1:16] + linked[17:]))
        alone = market["disconnected"]["profiles"]
        self.assertEqual(alone[0]["price_ranges"]["both"], [840, 100000])
        self.assertEqual(alone[16]["price_ranges"]["both"], [1, 839])

    def test_whole_cent_ties(self):
        s = example()
        s["scenarios"] = s["scenarios"][:1]
        s["scenarios"][0]["load"] = [a["capacity"] + 1 for a in s["agents"]]
        for a in s["agents"]:
            a.update(capacity=1, rush_cents=600)
        s["links"] = []
        m = council(s, price_cents=600)["linked"]
        self.assertEqual(len(m["nash"]), 32)
        self.assertEqual(m["nash"], m["cheapest"])
        for row in m["profiles"][1:-1]:
            self.assertEqual(row["price_ranges"]["both"], [600, 600])
            self.assertTrue(all(o["private_limit_cents"] == 599 for o in row["offices"]))

    def test_direct_repricing(self):
        def contains(pair, price):
            return pair is not None and pair[0] <= price <= pair[1]

        for s, pct in draws():
            if len(s["agents"]) > 4:
                continue
            initial = council(s, block_ratio=pct / 100)
            prices = {1, 100000, 301}
            for arm in ("linked", "disconnected"):
                for row in initial[arm]["profiles"]:
                    for interval in row["price_ranges"].values():
                        if interval:
                            a, b = interval
                            prices.update([max(1, a - 1), a, b, min(100000, b + 1)])
            for price in prices:
                priced = council(s, block_ratio=pct / 100, price_cents=price)
                for arm in ("linked", "disconnected"):
                    for row in initial[arm]["profiles"]:
                        key, ranges = row["key"], row["price_ranges"]
                        stable = key in priced[arm]["nash"]
                        cheap = key in priced[arm]["cheapest"]
                        self.assertEqual(contains(ranges["nash"], price), stable)
                        self.assertEqual(contains(ranges["cheapest"], price), cheap)
                        self.assertEqual(contains(ranges["both"], price), stable and cheap)

    @unittest.skipUnless(shutil.which("node"), "the independent solver runs under Node")
    def test_parity(self):
        code = (STATIC / "market.js").read_text() + (STATIC / "council.js").read_text()
        code += """
const items=JSON.parse(require("fs").readFileSync(0,"utf8"));
console.log(JSON.stringify(items.map(([s,p])=>solveCouncil(s,s.slot_cents,p))));
"""
        items = list(draws())
        out = subprocess.check_output(["node", "-e", code], input=json.dumps(items), text=True)
        for (s, pct), result in zip(items, json.loads(out), strict=True):
            official = council(s, block_ratio=pct / 100)
            del official["checkpoint"], official["caveats"]
            self.assertEqual(official, result)


if __name__ == "__main__":
    unittest.main()
