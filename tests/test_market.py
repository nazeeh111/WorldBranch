"""Cross-language parity and spending, clock, intervention and opportunity-cost checks."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path
from random import Random

from worldbranch.market import example, simulate, validate
from worldbranch.server import STATIC


class Exchange(unittest.TestCase):
    def test_inputs(self):
        spec = example()
        source = Path(__file__).parents[1] / "examples" / "market.json"
        self.assertEqual(spec, json.loads(source.read_text()))
        for edit in (
            {"extra": 1},
            {"agents": []},
            {"issued": "2025-01-01T00:00:00Z"},
            {"issued": "2025-02-06T13:29:59Z"},
            {"buyer": "VA"},
            {"slot_cents": True},
            {"seed": -1},
            {"title": ""},
        ):
            with self.assertRaises(ValueError):
                validate({**spec, **edit})
        for key, value in [
            ("cost_cents", 1002),
            ("price_cents", 1203),
            ("seller", "NY"),
            ("units", -1),
        ]:
            bad = example()
            bad["links"][0][key] = value
            with self.assertRaises(ValueError):
                validate(bad)
        with self.assertRaises(ValueError):
            simulate(spec, budget=311)

    def test_real_counts(self):
        s = example()
        r = simulate(s)
        self.assertEqual(r["calls"], 312)
        self.assertTrue(r["reversal"])
        self.assertEqual(r["worlds"]["linked"]["buyer"]["gain"], -15916)
        self.assertEqual(r["worlds"]["alone"]["buyer"]["gain"], 95438)
        self.assertEqual(r["worlds"]["linked"]["system"]["gain"], -126716)
        self.assertEqual([x["link"] for x in r["cuts"] if x["flips"]], [0, 1])
        self.assertAlmostEqual(r["threshold"], 95438 / 111354)
        self.assertEqual(r["trace"]["checkpoint"], validate(s).id)
        for trial in zip(*r["trace"]["branches"].values(), strict=True):
            self.assertEqual(len({row["id"] for row in trial}), 1)
            for row in trial:
                self.assertEqual(sum(row["accounts"]), row["system"])
        self.assertEqual(simulate({**s, "seed": 99})["worlds"], r["worlds"])

    @unittest.skipUnless(shutil.which("node"), "parity requires Node")
    def test_node_crosscheck(self):
        rng = Random(705)
        specs = [example()]
        for k in range(30):
            base = example()
            base["block"] = rng.randint(1, 50)
            base["slot_cents"] = rng.randint(250, 1500)
            in_use = base["agents"][: rng.randint(2, 5)]
            for a in in_use:
                a["capacity"] = rng.randint(1, 110)
            base["agents"] = in_use
            base["scenarios"] = base["scenarios"][: rng.randint(2, 11)]
            for q in base["scenarios"]:
                q["load"] = [rng.randint(1, 150) for _ in in_use]
                q["weight"] = rng.randint(1, 16)
            base["links"] = [
                {
                    "seller": a["name"],
                    "customer": b["name"],
                    "price_cents": rng.randint(300, 1100),
                    "cost_cents": rng.randint(1, 299),
                    "units": rng.randint(0, 40),
                }
                for a in in_use
                for b in in_use
                if a != b and rng.random() < 0.6
            ]
            base["seed"] = rng.randint(0, 2**32 - 1)
            specs.append(base)
        script = (
            (STATIC / "market.js").read_text()
            + """
const sample=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
process.stdout.write(JSON.stringify(sample.map(x=>simulateMarket(x))));
"""
        )
        raw = subprocess.check_output(
            ["node", "-e", script], input=json.dumps(specs).encode(), timeout=120
        )
        for spec, other in zip(specs, json.loads(raw), strict=True):
            actual = simulate(spec)
            self.assertEqual(other["branches"], actual["trace"]["branches"])
            for field in ["cuts", "threshold", "reversal", "calls", "max_slot_cents", "worlds"]:
                self.assertEqual(other[field], actual[field], field)
