"""Verify the portable stockroom plan and its exact conditional decision."""

import json
import unittest
from itertools import product

from worldbranch.engine import Checkpoint, canonical, digest
from worldbranch.simulation import Simulation
from worldbranch.stockroom import DEFAULTS, plan, presets, step


class StockroomPlan(unittest.TestCase):
    def test_offline_plans_round_trip(self):
        book = json.loads(canonical(presets()))
        self.assertEqual(book[0], plan())
        self.assertEqual(len({case["id"] for case in book}), len(book))
        for case in book:
            self.assertEqual(case, plan(**case["params"]))
            self.assertNotIn("elapsed", canonical(case))
            self.assertEqual(case.pop("id"), digest(case))

    def test_resume_edited_actions_and_check_orders(self):
        case = plan(limit=3, dispatch_cents=137, transfer_cents=544, trial=2)
        frame = case["checkpoint"].copy()
        saved = frame.pop("id")
        checkpoint = Checkpoint.freeze(frame)
        self.assertEqual(checkpoint.id, saved)
        self.assertEqual(frame["tick"], 2)
        self.assertEqual([event["tick"] for event in case["prefix"]], [1, 2])
        self.assertEqual((case["calls"], case["saved_calls"]), (14, 6))
        simulation = Simulation(step, model=frame["model"])
        orders = []
        for branch in case["branches"].values():
            run = simulation.run(checkpoint, branch["action"], steps=3)
            self.assertEqual(run.id, branch["id"])
            self.assertEqual(list(run.events), branch["events"])
            self.assertEqual(sum(run.state["account_cents"].values()), branch["cost_cents"])
            orders.append([e["observation"]["orders"] for e in run.events])
            moved = run.events[0]["observation"]["moved"]
            self.assertEqual(moved, 3 if branch["reroute"] else 0)
        self.assertEqual(orders, [orders[0]] * 4)

    def test_value_is_independent_of_one_sampled_future(self):
        a, b = plan(trial=1), plan(trial=4)
        self.assertEqual(a["checkpoint"]["state"], b["checkpoint"]["state"])
        sent = [r["branches"]["reroute"]["events"][0]["observation"]["moved"] for r in (a, b)]
        self.assertEqual(sent, [5, 6])
        self.assertEqual(a["value"], b["value"])
        self.assertEqual(a["value"]["gain_cents"], 1125)

        low, high = plan(), plan(delay_percent=80)
        self.assertEqual(low["branches"], high["branches"])
        self.assertEqual(low["value"]["keep_cents"], 9600)
        self.assertEqual(low["value"]["reroute_cents"], 8400)
        self.assertEqual(low["value"]["decision"], "reroute")
        self.assertEqual(high["value"]["gain_cents"], -960)
        self.assertEqual(high["value"]["decision"], "keep")
        self.assertIsNone(high["value"]["dispatch_break_even_cents"])
        self.assertEqual(low["value"]["dispatch_break_even_cents"], 1800)
        self.assertAlmostEqual(low["value"]["break_even_percent"], 200 / 3)

    def test_independent_costs_for_all_limits(self):
        for limit in range(7):
            case = plan(
                trial=limit,
                limit=limit,
                bay_rush_cents=833,
                hill_rush_cents=1177,
                per_kit_cents=87,
                dispatch_cents=235,
                delay_percent=29,
            )
            stock = case["checkpoint"]["state"]["stock"]
            value = case["value"]
            self.assertEqual(value["paths"], 192)
            # Only these three quantities can affect costs. All other orders fit.
            keep = reroute = 0
            for bay3, hill3, hill4 in product(range(6, 10), range(1, 3), range(9, 12)):
                gap = bay3 - stock["Bay"]
                kits = min(gap, limit, stock["Hill"] - hill3)
                keep += 100 * 833 * gap + 29 * 1177 * (hill3 + hill4 - stock["Hill"])
                trip = 235 + 87 * kits if kits else 0
                reroute += 100 * (833 * (gap - kits) + trip)
                reroute += 29 * 1177 * (hill3 + hill4 + kits - stock["Hill"])
            self.assertEqual(value["keep_cents"], keep / 2400)
            self.assertEqual(value["reroute_cents"], reroute / 2400)
            self.assertEqual(value["gain_cents"], (keep - reroute) / 2400)
            self.assertEqual(value["decision"], "reroute" if keep > reroute else "keep")

    def test_ties_zero_shipments_and_fractional_cents(self):
        closed = plan(limit=0)
        self.assertIsNone(closed["first_divergence"]["reroute"])
        self.assertEqual(closed["value"]["gain_cents"], 0)
        self.assertIsNone(closed["value"]["break_even_percent"])
        self.assertIsNone(closed["value"]["dispatch_break_even_cents"])
        tie = plan(limit=1, delay_percent=25)["value"]
        self.assertEqual(tie["break_even_percent"], 25)
        self.assertEqual(tie["decision"], "keep")
        self.assertEqual(tie["dispatch_break_even_cents"], 600)
        tiny = plan(
            trial=1,
            delay_percent=13,
            bay_rush_cents=1,
            hill_rush_cents=1,
            dispatch_cents=5,
            per_kit_cents=0,
        )["value"]
        self.assertEqual(tiny["gain_cents"], 0.0025)
        self.assertEqual(tiny["decision"], "reroute")

    def test_transfers_change_accounts_only(self):
        a, b = plan(transfer_cents=0), plan(transfer_cents=999)
        self.assertEqual(a["checkpoint"], b["checkpoint"])
        self.assertEqual(a["value"], b["value"])
        for name in a["branches"]:
            x, y = a["branches"][name], b["branches"][name]
            self.assertEqual(x["cost_cents"], y["cost_cents"])
            before = x["events"][-1]["observation"]["account_cents"]
            after = y["events"][-1]["observation"]["account_cents"]
            transfer = 999 * x["events"][0]["observation"]["moved"]
            self.assertEqual(after["Bay"] - before["Bay"], transfer)
            self.assertEqual(before["Hill"] - after["Hill"], transfer)

    def test_reject_invalid_inputs(self):
        for key in DEFAULTS:
            for value in (-1, True, 1.5, "1", None, 2**32):
                with self.assertRaisesRegex(ValueError, key):
                    plan(**{key: value})
        for patch in ({"limit": 7}, {"delay_percent": 101}, {"per_kit_cents": 1000001}, {"x": 0}):
            with self.assertRaises(ValueError):
                plan(**patch)
