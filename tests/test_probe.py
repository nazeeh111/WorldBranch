import unittest

from research.screen import schedule
from worldbranch import Panel, World, as_of
from worldbranch.decision import challenge
from worldbranch.probe import design, envelope, value


class Probe(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.nh = Panel(as_of("2026-12-23"))

    def test_identical(self):
        for n in (0, 20, 100):
            v = value(100, -70, 0.07, 0.07, n)
            self.assertAlmostEqual(v["gross_value"], 0)
            w = value(100, -70, 1, 0, n)
            self.assertAlmostEqual(w["gross_value"], 35 if n else 0)
        self.assertEqual(value(100, 70, 0.2, 0.8, 100)["gross_value"], 0)

    def test_continuity(self):
        c = challenge(self.nh, "NH")
        v = design(c)
        self.assertGreater(v["gross_value"], 0)
        self.assertLess(v["gross_value"], v["best_possible"])
        self.assertGreaterEqual(design(c, 300)["gross_value"], v["gross_value"])
        self.assertEqual(v["route"], ["MA", "NH"])
        self.assertEqual(v["rule"][0]["action"], "wait")
        self.assertEqual(v["rule"][-1]["action"], "reserve")
        self.assertIsNone(design({"observation": None}, 1))

    def test_extremes(self):
        s = "NH"
        p = self.nh
        c = p.contract(s)
        active = p.effects(s)
        from worldbranch.world import position

        bounds = envelope(active, p.local[position(s)], c)
        for side, direction in (("min", -1), ("max", 1)):
            edits = [[a["work"], a["home"], 0.0] for a in active if direction * a["impact"] < 0]
            shift = p.move(World(edges=edits))[position(s)]
            self.assertAlmostEqual(shift, bounds[side + "_shift"])

    def test_budget(self):
        for b in (0, 30, 738, 3978):
            result = schedule(self.nh, b)
            self.assertLessEqual(result["spent"], b)
            for r in result["offices"]:
                self.assertLessEqual(r["loss"], r["bound"] + 1e-6)
                if r["certified"] or b == 3978:
                    self.assertEqual(r["act"], r["full"])
