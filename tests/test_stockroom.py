"""Check the paired meal-kit example against physical flows and outside charges."""

import unittest
from contextlib import redirect_stdout
from io import StringIO
from itertools import product

from examples.stockroom import ACTIONS, ORDERS, experiment, opening, report, serve, step
from worldbranch.engine import Checkpoint
from worldbranch.simulation import Simulation


class Stockroom(unittest.TestCase):
    def test_reversal(self):
        prefix, split = experiment()
        self.assertEqual(prefix.state["stock"], {"Bay": 0, "Hill": 8})
        self.assertEqual((prefix.calls, split.calls, split.saved_calls), (2, 12, 6))
        self.assertEqual(
            split.first_divergence,
            {"keep": None, "reroute": 3, "late_keep": 4, "late_reroute": 3},
        )
        branches = split.branches
        actual = {k: sum(r.state["account_cents"].values()) for k, r in branches.items()}
        self.assertEqual(
            actual, {"keep": 9000, "reroute": 4200, "late_keep": 12600, "late_reroute": 15000}
        )
        # Delivery timing cannot affect decisions made before the truck arrives.
        for policy in ("keep", "reroute"):
            self.assertEqual(branches[policy].events[0], branches["late_" + policy].events[0])
        text = StringIO()
        with redirect_stdout(text):
            report(prefix, split)
        for phrase in ("$48.00", "$24.00", "2/3"):
            self.assertIn(phrase, text.getvalue())

    def test_all_orders_against_independent_costs(self):
        def histories(store):
            return product(*(range(low, high + 1) for low, high in ORDERS[store]))

        total = from_example = 0
        for bay, hill in product(histories("Bay"), histories("Hill")):
            total += 1
            # Bay runs short by day 3. Hill has six or more spare kits that day.
            # Without its truck, Hill consumes all its initial kits by day 4.
            bay_gap = sum(bay[:3]) - 6
            hill_gap = sum(hill[:4]) - 14
            costs = {}
            for name, action in ACTIONS.items():
                state = opening()
                for day, (b, h) in enumerate(zip(bay, hill, strict=True), 1):
                    serve(state, action, day, {"Bay": b, "Hill": h})
                sent = min(6, bay_gap) if action["reroute"] else 0
                bay_cost = 1000 * (bay_gap - sent) + (600 + 400 * sent if sent else 0)
                hill_rush = hill_gap + sent if action["hill_day"] == 5 else 0
                hill_cost = 1200 * hill_rush - 300 * sent
                self.assertEqual(
                    state["account_cents"], {"Bay": bay_cost, "Hill": hill_cost}, (bay, hill, name)
                )
                costs[name] = sum(state["account_cents"].values())
            if bay[:2] == hill[:2] == (3, 3):
                from_example += 1
                self.assertEqual(costs["keep"] - costs["reroute"], 4800)
                self.assertEqual(costs["late_keep"] - costs["late_reroute"], -2400)
        self.assertEqual((total, from_example), (3072, 192))

    def test_reject_unrelated_checkpoint(self):
        prefix, _ = experiment()
        _, alternate = experiment(trial=1)
        with self.assertRaisesRegex(ValueError, "checkpoint"):
            report(prefix, alternate)

    def test_replay_from_checkpoint_with_kits_in_transit(self):
        prefix, split = experiment()
        sim = Simulation(step, model="stockroom/v1")
        for name, action in ACTIONS.items():
            day3 = sim.run(prefix.checkpoint, action, steps=1)
            self.assertEqual(day3.state["truck"], {"Bay": 8, "Hill": 16})
            restored = Checkpoint(day3.checkpoint.payload, day3.checkpoint.id)
            tail = sim.run(restored, action, steps=2)
            original = split.branches[name]
            self.assertEqual(tail.id, original.id)
            self.assertEqual(day3.events + tail.events, original.events)

    def test_conservation_and_paired_orders(self):
        for trial in range(24):
            prefix, split = experiment(trial=trial)
            orders = [e["observation"]["orders"] for e in split.branches["keep"].events]
            for name, run in split.branches.items():
                self.assertEqual([e["observation"]["orders"] for e in run.events], orders)
                prev = opening()
                external = 0
                for event in prefix.events + run.events:
                    day, row = event["tick"], event["observation"]
                    moved = row["moved"]
                    if day != 3 or not ACTIONS[name]["reroute"]:
                        self.assertEqual(moved, 0)
                    self.assertTrue(0 <= moved <= 6)
                    self.assertEqual(row["depot"], 24 if day < 3 else 0)
                    for store, load, incoming in (("Bay", 8, moved), ("Hill", 16, -moved)):
                        arrived = row["arrivals"][store]
                        ordered = row["orders"][store]
                        rush = row["rush"][store]
                        self.assertTrue(0 <= arrived <= prev["truck"][store])
                        self.assertTrue(0 <= rush <= ordered)
                        self.assertGreaterEqual(row["stock"][store], 0)
                        self.assertEqual(
                            row["truck"][store] + arrived,
                            prev["truck"][store] + (load if day == 3 else 0),
                        )
                        self.assertEqual(
                            row["stock"][store] + ordered,
                            prev["stock"][store] + arrived + incoming + rush,
                        )
                    external += 1000 * row["rush"]["Bay"] + 1200 * row["rush"]["Hill"]
                    if moved:
                        external += 600 + 100 * moved
                    self.assertEqual(sum(row["account_cents"].values()), external)
                    self.assertEqual(
                        row["account_cents"]["Hill"] - prev["account_cents"]["Hill"],
                        1200 * row["rush"]["Hill"] - 300 * moved,
                    )
                    prev = row
                self.assertEqual(run.state, {key: prev[key] for key in opening()})

    def test_hill_fills_its_own_orders_first(self):
        sim = Simulation(step, model="stockroom/v1")
        for stock, expected in ((8, 0), (9, 1)):
            initial = opening()
            initial["stock"]["Hill"] = stock
            run = sim.run(sim.start(initial, seed=17), ACTIONS["reroute"], steps=3)
            self.assertEqual(run.events[-1]["observation"]["moved"], expected)
            self.assertEqual(run.state["stock"]["Hill"], 0)
            self.assertEqual(sum(run.state["account_cents"].values()), 9000 - 300 * expected)
