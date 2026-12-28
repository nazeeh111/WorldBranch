"""Check simulated answers against clearing accounts and independent reruns."""

import json
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from worldbranch.briefing import briefing, interview
from worldbranch.market import clear, simulate


def example():
    return json.loads((Path(__file__).parents[1] / "examples" / "market.json").read_text())


def small_market():
    """One seller serves a second customer only when the buyer reserves."""
    spec = example()
    spec.update(
        buyer="Desk",
        agents=[
            {"name": name, "capacity": cap, "rush_cents": 500}
            for name, cap in (("Desk", 0), ("Spare", 1), ("Other", 0))
        ],
        links=[
            {
                "seller": "Spare",
                "customer": name,
                "units": 1,
                "price_cents": price,
                "cost_cents": 100,
            }
            for name, price in (("Desk", 300), ("Other", 200))
        ],
        scenarios=[dict(spec["scenarios"][0], id="busy", load=[1, 0, 1])],
        slot_cents=150,
        block=1,
    )
    return spec


class SimulatedInterviews(unittest.TestCase):
    def test_pack_is_local_compact_and_tied_to_the_exact_run(self):
        spec = example()
        original = deepcopy(spec)
        run = simulate(spec)
        with patch("worldbranch.briefing.clear", wraps=clear) as replay:
            pack = briefing(spec)
        self.assertEqual(spec, original)
        self.assertEqual(pack, briefing(spec))
        self.assertEqual(pack, json.loads(json.dumps(pack, allow_nan=False)))
        self.assertLess(len(json.dumps(pack)), len(json.dumps(run["trace"])))
        self.assertIs(pack["simulated"], True)
        self.assertEqual(pack["label"], "SIMULATED")
        self.assertEqual(pack["trace_id"], run["trace"]["id"])
        self.assertEqual(pack["checkpoint"], run["trace"]["checkpoint"])
        self.assertEqual(pack["market_calls"], run["calls"])
        self.assertEqual(pack["replay_calls"], replay.call_count)
        self.assertEqual(replay.call_count, 4)
        self.assertEqual(
            [p["id"] for p in pack["participants"]], [a["name"] for a in spec["agents"]]
        )
        self.assertEqual({q["id"] for q in pack["questions"]}, {"act", "pay", "failure", "test"})
        for p in pack["participants"]:
            self.assertEqual(set(p["answers"]), {"act", "pay", "failure", "test"})
            for answer in p["answers"].values():
                self.assertTrue(answer["personal"] and answer["joint"])
                refs = " ".join(answer["refs"])
                self.assertIn(run["trace"]["id"][:12], refs)
                if "scenario" in answer:
                    self.assertIn(answer["scenario"], refs)
                    self.assertIn(answer["scenario"], {s["id"] for s in spec["scenarios"]})

    def test_new_york_and_seller_interests_on_matching_rows(self):
        spec = example()
        ny = interview(spec, "NY", "act")
        self.assertEqual(ny["label"], "SIMULATED")
        self.assertEqual(ny["prompt"], "Why act?")
        self.assertIn("waiting saves $159.16", ny["personal"])
        self.assertIn("waiting saves $1,267.16", ny["joint"])
        seller = interview(spec, "NJ", "pay")
        self.assertIn("NJ receives $774.00 net", seller["personal"])
        self.assertIn("Only NY pays the $20,531.20 reservation fee", seller["joint"])
        row = next(x for x in spec["scenarios"] if x["id"] == seller["scenario"])
        for reserve in (False, True):
            total = clear(spec, row, reserve)["system"]
            self.assertIn(f"${total / 100:,.2f}", seller["joint"])
        failure = interview(spec, "NJ", "failure")
        self.assertEqual(failure["link"], 0)
        self.assertIn("NJ → NY carries 387 slots", failure["personal"])
        self.assertIn("net cost rises by $774.00", failure["personal"])
        self.assertIn("total cost rises by $1,551.87", failure["joint"])
        self.assertIn("reserving saves $618.71", failure["joint"])
        self.assertIn("switches to reserve", failure["joint"])
        self.assertIn("NJ sells 387 slots", interview(spec, "NJ", "test")["personal"])

    def test_edited_world_can_reverse_the_buyer_but_not_the_group(self):
        spec = example()
        original = interview(spec, "NY", "act")
        del spec["links"][1]  # Drop Connecticut alone.
        edited = interview(spec, "NY", "act")
        self.assertNotEqual(original["trace_id"], edited["trace_id"])
        self.assertNotEqual(original["checkpoint"], edited["checkpoint"])
        self.assertIn("reserving saves $45.86", edited["personal"])
        self.assertIn("waiting saves $858.14", edited["joint"])
        self.assertIn("selects reserve", edited["joint"])
        self.assertIn("both choices cost the same", interview(spec, "CT", "act")["personal"])

    def test_replay_uses_the_branch_where_the_route_is_active(self):
        spec = small_market()
        failure = interview(spec, "Other", "failure")
        self.assertEqual((failure["link"], failure["branch"]), (1, "linked_reserve"))
        self.assertIn("Spare → Other carries 1 slot ", failure["personal"])
        self.assertIn("rises by $3.00", failure["personal"])
        self.assertIn("rises by $4.00", failure["joint"])
        self.assertIn("stays at reserve", failure["joint"])
        self.assertIn("Other buys 0 slots", interview(spec, "Other", "test")["personal"])
        self.assertIn("receives $1.00 net", interview(spec, "Spare", "pay")["personal"])

    def test_price_predictions_hold_on_rerun_including_ties_and_weighted_rows(self):
        spec = small_market()
        spec["links"] = []
        busy = spec["scenarios"][0]
        # With weight 3 on zero load, the one-slot buyer breaks even at 125 cents.
        spec["scenarios"].append(dict(busy, id="idle", load=[0, 0, 0], weight=3))
        for trial, price in (
            (example(), 795),
            (small_market(), 300),
            ({**spec, "slot_cents": 125}, 124),
            ({**spec, "slot_cents": 124}, 125),
        ):
            answer = interview(trial, trial["buyer"], "test")
            self.assertEqual(answer["slot_cents"], price)
            run = simulate({**trial, "slot_cents": price})["worlds"]["linked"]
            self.assertIn("select " + run["buyer"]["action"], answer["joint"])
            gain = run["system"]["gain"]
            if gain:
                verb = "reserving" if gain > 0 else "waiting"
                self.assertIn(f"{verb} saves ${abs(gain) / 100:,.2f}", answer["joint"])
            else:
                self.assertIn("both choices cost the same", answer["joint"])
        spec["slot_cents"] = 125
        self.assertIn("tie", interview(spec, "Desk", "act")["joint"])
        spec["agents"][0]["rush_cents"] += 1
        answer = interview(spec, "Desk", "act")
        self.assertIn("reserving saves less than $0.01", answer["personal"])
        self.assertIn("selects reserve", answer["joint"])

    def test_zero_capacity_routes_and_no_switch_at_any_valid_price(self):
        spec = small_market()
        spec["scenarios"][0]["load"] = [0, 0, 0]
        unused = interview(spec, "Desk", "failure")
        self.assertIn("carries no slots in any scenario", unused["personal"])
        self.assertEqual(unused["replay_calls"], 0)
        self.assertEqual(unused["link"], 0)
        self.assertNotIn("scenario", unused)
        for link in spec["links"]:
            link["units"] = 0
        spec["slot_cents"] = 1
        answer = interview(spec, "Desk", "failure")
        self.assertIn("no active route", answer["personal"])
        self.assertNotIn("link", answer)
        self.assertEqual(answer["replay_calls"], 0)
        test = interview(spec, "Desk", "test")
        self.assertGreater(test["slot_cents"], 1)
        self.assertIn("No allowed price changes", test["joint"])
        self.assertIn("select wait", test["joint"])

    def test_exact_choices_only_and_market_validation_still_applies(self):
        spec = small_market()
        for value in ("Who pays?", "pay now", None, ["pay"]):
            with self.assertRaisesRegex(ValueError, "question"):
                interview(spec, "Desk", value)
        with self.assertRaisesRegex(ValueError, "participant"):
            interview(spec, "Someone else", "pay")
        spec["scenarios"][0]["released"] = "2099-01-01T00:00:00Z"
        with self.assertRaisesRegex(ValueError, "released"):
            briefing(spec)
