"""Distribution-free bounds, known quantum answers and matched simulation traces."""

from __future__ import annotations

import json
import unittest
from itertools import product
from math import pi
from pathlib import Path
from random import Random

from worldbranch import Checkpoint, depend, paired_noise
from worldbranch.engine import digest
from worldbranch.mcp import call
from worldbranch.server import dispatch


class BinaryDependence(unittest.TestCase):
    def test_backup(self):
        spec = json.loads((Path(__file__).parents[1] / "examples" / "backup.json").read_text())
        x = depend(**spec)
        self.assertEqual(x["feasible"], [0, 0.1])
        self.assertEqual(x["switch"], 0.04)
        self.assertEqual(x["slope"], 1)
        self.assertEqual(x["worlds"]["independent"]["action"], "leave")
        self.assertEqual(x["worlds"]["alternative"]["action"], "protect")
        self.assertAlmostEqual(x["max_regret"]["leave"], 0.06)
        self.assertAlmostEqual(x["max_regret"]["protect"], 0.04)
        self.assertEqual(x["minimax"], "protect")
        self.assertFalse(x["invariant"])
        self.assertEqual(Checkpoint.freeze(x["checkpoint"]).id, x["trace"]["checkpoint"])

    def test_all_marginals_and_endpoints(self):
        rng = Random(17)
        for a, b in [
            *product([0, 0.5, 1], repeat=2),
            *((rng.random(), rng.random()) for i in range(20)),
        ]:
            lo, hi = max(0, a + b - 1), min(a, b)
            j = rng.uniform(lo, hi)
            one, two = [[rng.random() for i in range(4)] for action in range(2)]
            fee = rng.random() / 5
            out = depend(one, two, first=a, second=b, joint=j, fee=fee, draws=3, samples=0)
            self.assertAlmostEqual(out["probe"]["gross_value"], 0)
            for world in list(out["worlds"].values()) + out["endpoints"]:
                cells = world["weights"]
                self.assertAlmostEqual(sum(cells), 1)
                self.assertGreaterEqual(min(cells), 0)
                self.assertAlmostEqual(cells[2] + cells[3], a)
                self.assertAlmostEqual(cells[1] + cells[3], b)
            for i in range(21):
                q = lo + (hi - lo) * i / 20
                gain = (
                    sum((x - y) * v for x, y, v in zip(one, two, [1 - a - b + q, b - q, a - q, q]))
                    - fee
                )
                self.assertAlmostEqual(gain, out["endpoints"][0]["gain"] + out["slope"] * (q - lo))
                self.assertLessEqual(out["gain_range"][0] - 1e-12, gain)
                self.assertGreaterEqual(out["gain_range"][1] + 1e-12, gain)
            if out["switch"] is not None:
                self.assertAlmostEqual(
                    out["endpoints"][0]["gain"] + out["slope"] * (out["switch"] - lo), 0
                )

    def test_invalid(self):
        for edit in [
            {"joint": 0.2001},
            {"joint": -0.01},
            {"first": True},
            {"fee": float("nan")},
            {"leave": [1, 1]},
            {"protect": [0, 0, 1, 1.1]},
            {"budget": 7},
            {"first": 0.98, "second": 0.87, "joint": 0.8},
        ]:
            spec = dict(
                leave=[0, 1, 0, 0],
                protect=[0, 0, 1, 0],
                first=0.2,
                second=0.2,
                joint=0.16,
                fee=0,
                draws=2,
            )
            with self.assertRaises(ValueError):
                depend(**{**spec, **edit})


class CorrelatedCircuit(unittest.TestCase):
    def test_bell_projection(self):
        # On Phi+, matching Pauli errors preserve the state up to global phase.
        for a, b in product("xyz", repeat=2):
            case = paired_noise(errors=a + b, draws=4)
            self.assertEqual(case["checkpoint"]["risk"]["leave"], [0, 1, 1, int(a != b)])
            self.assertEqual(case["checkpoint"]["risk"]["protect"], [0, 1, 0, 1])
            self.assertEqual(case["program_id"], digest(case["program"]))

    def test_same_data_opposite_decision(self):
        x = paired_noise()
        self.assertTrue(x["reversal"])
        self.assertAlmostEqual(x["switch"], 0.05)
        self.assertAlmostEqual(x["worlds"]["independent"]["gain"], 0.0712)
        self.assertAlmostEqual(x["worlds"]["alternative"]["gain"], -0.1)
        self.assertEqual(
            x["probe"]["rule"],
            [
                {"from": 0, "through": 2, "action": "leave"},
                {"from": 3, "through": 20, "action": "protect"},
            ],
        )
        self.assertAlmostEqual(x["probe"]["gross_value"], 0.02722249749)
        self.assertEqual(x, paired_noise(**x["program"]))
        trace = x["trace"]
        self.assertEqual(trace["calls"], 4 * 128)
        for draws in zip(*trace["branches"].values(), strict=True):
            self.assertEqual(len({r["uniform"] for r in draws}), 1)
            self.assertEqual(len({r["events"][0] for r in draws}), 1)
            self.assertEqual(draws[0]["events"], draws[1]["events"])
            self.assertEqual(draws[2]["events"], draws[3]["events"])
        self.assertEqual(
            paired_noise(joint=0.05, draws=2)["worlds"]["alternative"]["action"], "leave"
        )

    def test_bases_and_programs(self):
        plain = paired_noise(decode=[], draws=10)
        self.assertTrue(plain["invariant"])
        self.assertFalse(plain["probe"]["distinct"])
        self.assertAlmostEqual(plain["probe"]["gross_value"], 0)
        for r in plain["checkpoint"]["risk"]["leave"]:
            self.assertAlmostEqual(r, 0.5)
        sep = paired_noise(prepare=[["h", 0]], decode=[["h", 0]], draws=8)
        self.assertTrue(sep["invariant"])
        self.assertEqual(sep["slope"], 0)
        self.assertIsNone(sep["switch"])
        self.assertEqual(sep["checkpoint"]["risk"]["leave"], [0, 0, 1, 1])
        ry = paired_noise(
            qubits=3,
            prepare=[["ry", 2, pi / 3]],
            decode=[["ry", 2, -pi / 3]],
            wires=[2, 0],
            target="000",
            draws=8,
        )
        self.assertAlmostEqual(ry["checkpoint"]["risk"]["leave"][2], 0.75)
        self.assertAlmostEqual(ry["checkpoint"]["risk"]["protect"][2], 0)
        self.assertEqual(ry["minimax"], "protect")

    def test_limits_and_transport(self):
        for edit in [
            {"errors": "z"},
            {"target": "ZZ"},
            {"wires": [0, 0]},
            {"qubits": 1},
            {"decode": [["h", 0]] * 257},
            {"budget": 11, "draws": 3},
            {"target": "0" * 12, "qubits": 12, "decode": [["h", 0]] * 100},
        ]:
            with self.assertRaises(ValueError):
                paired_noise(**edit)
        mcp = call("wb_noise", {})
        api = dispatch("noise", {})
        self.assertEqual(mcp["trace_id"], api["trace"]["id"])
        self.assertEqual(json.loads(api["file"])["program_id"], mcp["program_id"])
        self.assertEqual(api["switch"], mcp["switch"])
        with self.assertRaises(ValueError):
            call("wb_noise", {"file": "ignored"})
