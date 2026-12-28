"""Independent policy enumeration and forward checks for single-route sampling."""

import json
import unittest
from fractions import Fraction
from itertools import product

from worldbranch import Panel, World, as_of, challenge
from worldbranch.audit_design import _optimize, design
from worldbranch.probe import value


def exhaustive(g1, g2, p1, p2, cap, cents, w):
    """List all ordered decision trees, even policies that depend on hit order."""
    # Each tree's gross payoff and length in the two networks, respectively.
    stop = [(0, 0, 0, 0), (g1, g2, 0, 0)]
    trees = stop
    for _ in range(cap):
        trees = stop + [
            (
                hit[0] * p1 + miss[0] * (1 - p1),
                hit[1] * p2 + miss[1] * (1 - p2),
                1 + hit[2] * p1 + miss[2] * (1 - p1),
                1 + hit[3] * p2 + miss[3] * (1 - p2),
            )
            for hit, miss in product(trees, repeat=2)
        ]
    baseline = max(0, w * g1 + (1 - w) * g2)
    scores = []
    for left, right, n, m in trees:
        count = w * n + (1 - w) * m
        net = w * left + (1 - w) * right - baseline - count * cents / 100
        scores.append((net, -count))
    return max(scores)


class Sampling(unittest.TestCase):
    def test_all_ordered_trees(self):
        for inputs in (
            (4, -3, 0.25, 0.75, 3, 25, 0.5),
            (-4, 2, 0.5, 0.25, 3, 0, 0.25),
            (-2, 1, 0, 0.75, 3, 25, 0.5),
            (1, -1, 1, 0, 3, 50, 0.5),  # paying to learn exactly breaks even
            (2, -1, 0.5, 0.5, 3, 0, 0.75),
            (3, -2, 0.5, 1, 3, 0, 0),
            (3, -2, 0, 1, 3, 0, 1),
        ):
            with self.subTest(inputs=inputs):
                plan = _optimize(*inputs)
                self.assertEqual((plan.net, -plan.count), exhaustive(*inputs))

    def test_zero_mass_and_tiny_mass(self):
        plan = _optimize(1, -1, 0, 1, 3, 40, 0.5)
        self.assertEqual((plan.net, plan.count, plan.size), (Fraction(1, 10), 1, 1))
        self.assertEqual(plan.cap_net, Fraction(-7, 10))
        self.assertEqual(
            [r["action"] for r in plan.policy[2]["rule"]], ["reserve", "impossible", "wait"]
        )
        # Both all-hit likelihoods underflow in ordinary floating point.
        tiny = _optimize(1, -1, 1e-9, 2e-9, 100, 0, 0.5)
        self.assertEqual(tiny.policy[-1]["rule"][-1]["action"], "wait")
        self.assertEqual(tiny.net, tiny.cap_net)
        self.assertGreater(tiny.net, 0)


class Audit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.panel = Panel(as_of("2026-12-23"))
        cls.result = design(cls.panel, "NH")

    def test_scope_and_fixed_values(self):
        d = self.result
        c = challenge(self.panel, "NH")
        self.assertEqual(d["forecast_id"], c["forecast_id"])
        self.assertEqual(d["alternative"], c["compare"])
        self.assertEqual(d["best"]["route"], c["probe"]["route"])
        self.assertAlmostEqual(d["best"]["at_cap"]["gross_value"], c["probe"]["gross_value"])
        self.assertEqual(d["policy"][-1]["rule"], c["probe"]["rule"])
        self.assertEqual(json.loads(json.dumps(d, allow_nan=False)), d)
        # For the half-strength comparison all positive-excess routes differ.
        expected = {(e["work"], e["home"]) for e in self.panel.effects("NH") if e["excess"] > 0}
        self.assertEqual({tuple(r["route"]) for r in d["routes"]}, expected)
        self.assertEqual(len(d["routes"]), len(expected))
        self.assertTrue(any(r["cap"] == 0 for r in d["routes"]))
        last = d["best_possible"]
        for route in d["routes"]:
            self.assertEqual(route["cap"], min(int(route["excess"]), d["records"]))
            self.assertLessEqual(route["net_value"], last)
            last = route["net_value"]
            self.assertLessEqual(route["fixed"]["net_value"], last)
            self.assertLessEqual(route["gross_value"], d["best_possible"])
            self.assertLessEqual(route["expected_records"], route["cap"])
            self.assertGreaterEqual(last, 0)
            inputs = (
                d["selected_gain"],
                d["other_gain"],
                route["selected_rate"],
                route["other_rate"],
            )
            at_cap = value(*inputs, route["cap"])
            self.assertAlmostEqual(route["at_cap"]["gross_value"], at_cap["gross_value"])
            if route["at_cap"]["gross_value"]:
                fixed = max(
                    value(*inputs, n)["gross_value"] - n * d["cost_cents"] / 100
                    for n in range(route["cap"] + 1)
                )
                self.assertAlmostEqual(route["fixed"]["net_value"], fixed)

    def test_replay_compressed_policy(self):
        d = self.result
        best = d["best"]
        w = d["prior_selected"]
        gross = -max(0, d["prior_gain"])
        count = 0
        for weight, p, gain in (
            (w, best["selected_rate"], d["selected_gain"]),
            (1 - w, best["other_rate"], d["other_gain"]),
        ):
            live = [weight]
            stopped = 0
            for n, row in enumerate(d["policy"]):
                self.assertEqual(row["records"], n)
                after = [0] * (n + 2)
                actions = []
                for rule in row["rule"]:
                    self.assertEqual(rule["from"], len(actions))
                    actions.extend([rule["action"]] * (rule["through"] - rule["from"] + 1))
                self.assertEqual(len(actions), n + 1)
                for x, action in enumerate(actions):
                    if action == "sample":
                        self.assertLess(n, best["cap"])
                        count += live[x]
                        after[x] += live[x] * (1 - p)
                        after[x + 1] += live[x] * p
                    else:
                        self.assertIn(action, ("reserve", "wait"))
                        stopped += live[x]
                        if action == "reserve":
                            gross += live[x] * gain
                live = after
            self.assertAlmostEqual(stopped, weight)
        self.assertAlmostEqual(best["expected_records"], count)
        self.assertAlmostEqual(best["gross_value"], gross)
        self.assertAlmostEqual(best["expected_cost"], count * d["cost_cents"] / 100)
        self.assertAlmostEqual(best["net_value"], gross - best["expected_cost"])
        self.assertGreater(best["net_value"], d["best_fixed"]["net_value"])

    def test_price_changes_the_route_and_the_case_for_sampling(self):
        mixed = design(self.panel, "NH", cost_cents=13)
        self.assertEqual(mixed["best"]["route"], ["MA", "NH"])
        self.assertEqual(mixed["best_fixed"]["route"], ["VT", "NH"])
        self.assertEqual(mixed["best_fixed"]["records"], 27)
        d = design(self.panel, "NH", cost_cents=25)
        self.assertEqual(d["best"]["route"], ["VT", "NH"])
        self.assertEqual(d["best"]["cap"], 27)
        self.assertGreater(d["best"]["net_value"], 1)
        self.assertEqual(d["best_fixed"]["records"], 0)
        self.assertIsNone(d["best_fixed"]["route"])

    def test_free_information(self):
        free = design(self.panel, "NH", cost_cents=0)
        self.assertEqual(free["best"]["net_value"], free["best_fixed"]["gross_value"])
        self.assertLess(free["best"]["expected_records"], free["best_fixed"]["records"])
        same_action = design(self.panel, "CA", cost_cents=0)
        self.assertEqual(same_action["best_possible"], 0)
        self.assertEqual(same_action["recommendation"], "no_sample")

    def test_removed_route(self):
        world = World(edges=(("MA", "NH", 0),))
        d = design(self.panel, "NH", world=world)
        self.assertEqual(d["alternative"], "acs20")
        self.assertEqual(len(d["routes"]), 1)
        self.assertEqual(d["best"]["selected_rate"], 0)
        self.assertEqual(d["without_sample"], "wait")

    def test_no_sample(self):
        for options in ({"cost_cents": 100}, {"weight": 0}, {"weight": 1}, {"records": 0}):
            with self.subTest(options=options):
                d = design(self.panel, "NH", **options)
                self.assertEqual(d["recommendation"], "no_sample")
                self.assertIsNone(d["best"])
                self.assertEqual(d["policy"], [])
                self.assertEqual(d["best_fixed"]["net_value"], 0)
                self.assertTrue(all(r["expected_records"] == 0 for r in d["routes"]))

    def test_validation(self):
        for key, bad in (
            ("records", [-1, 101, True, 2.5]),
            ("cost_cents", [-1, True, 1.5]),
            ("weight", [-1, 1.1, True, float("nan"), float("inf")]),
        ):
            for x in bad:
                with self.subTest(key=key, x=x), self.assertRaises(ValueError):
                    design(self.panel, "NH", **{key: x})
