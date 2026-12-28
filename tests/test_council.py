"""Check every buyer's incentives against the same shocks and cleared trades."""

import json
import unittest
from copy import deepcopy
from itertools import product
from random import Random
from unittest.mock import patch

from worldbranch.council import council
from worldbranch.market import clear, example, validate


def _market(names, shocks, routes=()):
    stamp = "2026-01-01T00:00:00Z"
    return {
        "schema": "worldbranch.market/1",
        "title": "Council test",
        "issued": stamp,
        "evidence": "Synthetic, known workloads",
        "buyer": names[0],
        "agents": [{"name": name, "capacity": 1, "rush_cents": 9} for name in names],
        "links": [
            {
                "seller": source,
                "customer": target,
                "units": 1,
                "price_cents": price,
                "cost_cents": 1,
            }
            for source, target, price in routes
        ],
        "scenarios": [
            {
                "id": str(i),
                "observed": stamp,
                "released": stamp,
                "weight": weight,
                "load": load,
            }
            for i, (weight, load) in enumerate(shocks)
        ],
        "block": 1,
        "slot_cents": 5,
        "seed": 17,
    }


def _bills(spec, key, linked):
    """Independent reference with regular supply and reservations tracked separately."""
    agents = spec["agents"]
    names = [a["name"] for a in agents]
    totals = [0] * len(names)
    purchased = [a["capacity"] if bit == "1" else 0 for a, bit in zip(agents, key, strict=True)]
    for shock in spec["scenarios"]:
        due = [block * spec["slot_cents"] for block in purchased]
        spare = []
        demand = []
        for i, a in enumerate(agents):
            filled = min(shock["load"][i], a["capacity"])
            spare.append(a["capacity"] - filled)
            demand.append(max(0, shock["load"][i] - filled - purchased[i]))
        for link in spec["links"] if linked else []:
            seller, buyer = names.index(link["seller"]), names.index(link["customer"])
            units = min(link["units"], spare[seller], demand[buyer])
            spare[seller] -= units
            demand[buyer] -= units
            due[buyer] += units * link["price_cents"]
            due[seller] -= units * (link["price_cents"] - link["cost_cents"])
        for i, a in enumerate(agents):
            totals[i] += shock["weight"] * (due[i] + demand[i] * a["rush_cents"])
    return totals


class Council(unittest.TestCase):
    def test_archive_and_original_single_office_rules(self):
        spec = example()
        original = deepcopy(spec)
        run = council(spec)
        self.assertEqual(spec, original)
        self.assertEqual(run["checkpoint"], validate(spec).id)
        self.assertEqual(json.loads(json.dumps(run, allow_nan=False)), run)
        self.assertEqual((run["scenarios"], run["weight"], run["calls"]), (26, 26, 1664))
        self.assertEqual([o["block"] for o in run["offices"]], [2560, 2057, 720, 2647, 1450])
        self.assertEqual(run["linked"]["nash"], ["00000"])
        self.assertEqual(run["disconnected"]["nash"], ["10000"])
        for world, connected in [("linked", True), ("disconnected", False)]:
            result = run[world]
            self.assertEqual(len(result["profiles"]), 32)
            self.assertEqual(result["nash"], result["cheapest"])
            self.assertEqual(result["trajectory"][-1]["key"], result["nash"][0])
            for profile in result["profiles"]:
                if len(profile["reserve"]) != 1:
                    continue
                index = profile["key"].index("1")
                owner = run["offices"][index]
                single = {**spec, "buyer": owner["name"], "block": owner["block"]}
                rows = [
                    clear(single, scenario, True, connected=connected)
                    for scenario in spec["scenarios"]
                ]
                for i, office in enumerate(profile["offices"]):
                    expected = sum(r["accounts"][i] * r["weight"] for r in rows)
                    self.assertEqual(office["weighted_cost_cents"], expected)
        self.assertEqual(run["linked"]["profiles"][0]["offices"][0]["gain_cents"], -15916)
        self.assertEqual(run["disconnected"]["profiles"][0]["offices"][0]["gain_cents"], 95438)

    def test_private_saving_can_make_the_market_more_expensive(self):
        run = council(price_cents=775)
        world = run["linked"]
        self.assertEqual(world["nash"], ["10000"])
        self.assertEqual(world["cheapest"], ["00000"])
        baseline, reserved = world["profiles"][0], world["profiles"][16]
        self.assertEqual(baseline["offices"][0]["gain_cents"], 53204)
        self.assertEqual(baseline["offices"][0]["externality_cents"], -110800)
        self.assertEqual(reserved["coalition_gain_cents"], 53204)
        self.assertEqual(reserved["spillover_cents"], -110800)
        self.assertEqual(reserved["loss_cents"], 57596)
        self.assertEqual(baseline["trade_units"], [387, 102, 48, 17])
        self.assertEqual(reserved["trade_units"], [0, 0, 0, 0])
        self.assertEqual(council(price_cents=725)["linked"]["cheapest"], ["10000"])

    def test_conditional_order_limits_hold_on_both_sides(self):
        for price in (752, 753, 795, 796):
            world = council(price_cents=price)["linked"]
            wait, buy = world["profiles"][0], world["profiles"][16]
            for row in wait, buy:
                self.assertEqual(row["offices"][0]["private_limit_cents"], 795)
                self.assertEqual(row["offices"][0]["system_limit_cents"], 752)
            self.assertEqual(wait["offices"][0]["gain_cents"] > 0, price <= 795)
            self.assertEqual(wait["cost_cents"] > buy["cost_cents"], price <= 752)
        spec = _market("AB", [(5, [2, 1]), (4, [1, 1])])
        # A ties at five cents. B has no use for a block at any positive price.
        a, b = council(spec)["linked"]["profiles"][0]["offices"]
        self.assertEqual((a["private_limit_cents"], a["system_limit_cents"]), (4, 4))
        self.assertEqual((b["private_limit_cents"], b["system_limit_cents"]), (None, None))

    def test_no_pure_equilibrium(self):
        # When A buys, B may be routed onto expensive C instead of cheap D.
        # When B buys, A faces less competition for D in the second shock.
        spec = _market(
            "ABCD",
            [(1, [2, 2, 0, 0]), (1, [2, 2, 1, 0])],
            [("C", "A", 3), ("C", "B", 8), ("D", "B", 3), ("D", "A", 3)],
        )
        run = council(spec)
        world = run["linked"]
        self.assertEqual(world["nash"], [])
        self.assertEqual(world["cycle_start"], 0)
        self.assertEqual(
            world["trajectory"],
            [
                {"key": "0000", "actors": ["A"]},
                {"key": "1000", "actors": ["B"]},
                {"key": "1100", "actors": ["A"]},
                {"key": "0100", "actors": ["B"]},
            ],
        )
        self.assertEqual(world["from_reserve"]["cycle_start"], 1)
        self.assertEqual(run["disconnected"]["nash"], ["1100"])
        self.assertIsNone(run["disconnected"]["cycle_start"])

    def test_a_cycle_can_coexist_with_other_pure_equilibria(self):
        spec = _market(
            "ABCD",
            [(1, [2, 2, 0, 1]), (1, [2, 2, 1, 0])],
            [("C", "A", 3), ("C", "B", 3), ("D", "B", 3), ("D", "A", 3)],
        )
        world = council(spec)["linked"]
        self.assertEqual(world["nash"], ["0100", "1000"])
        self.assertEqual(world["cycle_start"], 0)
        self.assertEqual([s["key"] for s in world["trajectory"]], ["0000", "1100"])

    def test_weighted_ties_and_no_lending_purchased_capacity(self):
        spec = _market("AB", [(5, [2, 2]), (4, [1, 1])], [("A", "B", 3)])
        run = council(spec)
        self.assertEqual(run["weight"], 9)
        self.assertEqual(run["linked"]["nash"], ["00", "01", "10", "11"])
        self.assertEqual(run["linked"]["cheapest"], run["linked"]["nash"])
        self.assertEqual(run["linked"]["trajectory"], [{"key": "00", "actors": []}])
        self.assertEqual(run["linked"]["from_reserve"]["trajectory"], [{"key": "11", "actors": []}])
        spec["scenarios"][0]["load"] = [1, 2]
        run = council(spec)
        self.assertEqual(run["linked"], run["disconnected"])
        self.assertEqual(run["linked"]["profiles"][2]["trade_units"], [0])
        spec["scenarios"][0]["weight"] = 6
        run = council(spec)
        self.assertEqual(run["linked"]["nash"], ["01"])
        self.assertEqual(run["linked"]["profiles"][0]["offices"][1]["regret_cents"], 0.4)

    def test_independent_multibuyer_reference_across_weighted_markets(self):
        rng = Random(748)
        for n in range(2, 7):
            names = "ABCDEF"[:n]
            shocks = [(rng.randint(1, 9), [rng.randint(0, 9) for _ in names]) for _ in range(7)]
            routes = [(i, j, rng.randrange(2, 9)) for i in names for j in names if i != j]
            rng.shuffle(routes)
            spec = _market(names, shocks, routes)
            for office in spec["agents"]:
                office["capacity"] = rng.randrange(1, 6)
            run = council(spec, block_ratio=1)
            for world in ("linked", "disconnected"):
                profiles = run[world]["profiles"]
                expected = {
                    "".join(k): _bills(spec, k, world == "linked") for k in product("01", repeat=n)
                }
                self.assertEqual([p["key"] for p in profiles], list(expected))
                for p in profiles:
                    bills = expected[p["key"]]
                    self.assertEqual(p["weighted_cost_cents"], sum(bills))
                    self.assertAlmostEqual(
                        p["cost_cents"],
                        p["reservation_cents"] + p["handling_cents"] + p["rush_cents"],
                    )
                    self.assertAlmostEqual(
                        p["gain_cents"], p["coalition_gain_cents"] + p["spillover_cents"]
                    )
                    switches = []
                    for i, o in enumerate(p["offices"]):
                        self.assertEqual(o["weighted_cost_cents"], bills[i])
                        flip = list(p["key"])
                        flip[i] = "0" if o["reserve"] else "1"
                        alternative = expected["".join(flip)]
                        saving = bills[i] - alternative[i]
                        self.assertEqual(o["gain_cents"], saving / run["weight"])
                        self.assertEqual(o["regret_cents"], max(0, saving) / run["weight"])
                        self.assertEqual(
                            o["externality_cents"],
                            (sum(bills) - sum(alternative) - saving) / run["weight"],
                        )
                        if saving > 0:
                            switches.append(o["id"])
                    self.assertEqual(p["actors"], switches)
                    self.assertEqual(p["nash"], not switches)

    def test_input_caps_rounding_and_preflight(self):
        result = council(_market("ABCDEFGH", [(1, [1] * 8)]))
        self.assertEqual(result["calls"], 512)
        self.assertEqual(len(result["linked"]["profiles"]), 256)
        spec = _market("AB", [(1, [1, 1])])
        spec["agents"][0]["capacity"] = 0
        spec["agents"][1]["capacity"] = 100
        self.assertEqual([o["block"] for o in council(spec, block_ratio=0.145)["offices"]], [1, 14])
        with patch("worldbranch.council.clear") as clear_call:
            for bad in (
                {"block_ratio": True},
                {"block_ratio": float("nan")},
                {"block_ratio": 0},
                {"block_ratio": 1.1},
                {"price_cents": False},
                {"price_cents": 5.5},
                {"price_cents": -1},
                {"price_cents": 100001},
                {"budget": 7},
                {"budget": 8.0},
            ):
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    council(spec, **bad)
            with self.assertRaisesRegex(ValueError, "at most 8"):
                council(_market("ABCDEFGHI", [(1, [0] * 9)]))
            with self.assertRaisesRegex(ValueError, "scenario weight"):
                council(_market("AB", [(0, [1, 2])]))
            clear_call.assert_not_called()
