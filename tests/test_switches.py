"""Independent aggregate checks for the historical switch explorer."""

import json
import unittest

from worldbranch import switches
from worldbranch.geo import DATA


class HistoricalSwitches(unittest.TestCase):
    def test_accounting(self):
        paired = json.loads((DATA / "study.json").read_text())["paired"]
        unique = set()
        for key in ("local", "older", "half", "shuffle"):
            r = switches(key, reveal=True)
            self.assertEqual(r["denominator"], 4845)
            self.assertEqual(r["changes"], paired[key]["flips"])
            self.assertAlmostEqual(r["review"]["per_decision"], -paired[key]["regret"]["mean"])
            unique.update((x["day"], x["state"]) for x in r["cases"])
            self.assertEqual(
                switches(key, year="2025")["changes"] + switches(key, year="2026")["changes"],
                r["changes"],
            )
        self.assertEqual(len(unique), 95)
        self.assertEqual(switches("local", reveal=True)["review"]["helped"], 20)

    def test_hidden_and_state_views(self):
        wa = switches("older", state="WA")
        self.assertEqual(wa["changes"], 1)
        self.assertEqual(wa["denominator"], 95)
        x = wa["cases"][0]
        for k in ("settled", "resolved", "outcome"):
            self.assertNotIn(k, x)
        self.assertEqual(x["day"], "2026-07-02")
        revealed = switches("older", state="WA", year="2026", reveal=True)
        self.assertEqual(revealed["denominator"], 50)
        self.assertEqual(revealed["cases"][0]["settled"]["actual"], 5671)
        self.assertEqual(switches("older", state="AK")["changes"], 0)
        for bad in [{"state": "PR"}, {"comparator": "typo"}, {"year": "2024"}]:
            with self.assertRaises(ValueError):
                switches(**bad)
