"""Small-table exhaustive comparison independent of the residual search."""

import itertools
import random
import unittest

from worldbranch import Panel, World, as_of, issue
from worldbranch.transport import bounds, column_plan, limit, optimize, stress, verify_optimum


def solutions(raw, scale, k, sq):
    rows = []
    for u, row in enumerate(raw):
        choices = []
        for j, before in enumerate(row):
            maximum = limit(before, k, scale, sq[u][j])
            choices.append(
                range(-min(maximum, before - 1), maximum + 1) if j != u and before else [0]
            )
        rows.append([r for r in itertools.product(*choices) if sum(r) == 0])
    for table in itertools.product(*rows):
        if all(sum(col) == 0 for col in zip(*table)):
            yield table


class Transport(unittest.TestCase):
    def test_exhaustive(self):
        rng = random.Random(712)
        for n in [3, 4]:
            for _ in range(20):
                raw = [[rng.choice([0, 1, 2, 2, 3, 3]) for j in range(n)] for i in range(n)]
                sq = [[rng.choice([1, 3, 5, 6, 9]) for j in range(n)] for i in range(n)]
                for scale in ["relative", "survey"]:
                    possible = list(solutions(raw, scale, 5000, sq))
                    for i in range(n):
                        scores = rng.choices([-2, 0, 1, 3], k=n)
                        changes = optimize(raw, i, 5000, scale, sq, scores)
                        got = verify_optimum(raw, i, 5000, scale, sq, scores, changes)
                        optimum = max(
                            sum(sign * row[i] for sign, row in zip(scores, t)) for t in possible
                        )
                        self.assertEqual(got, optimum)
                        relaxed = column_plan(scores, *bounds(raw, i, 5000, scale, sq))
                        self.assertGreaterEqual(
                            sum(a * b for a, b in zip(scores, relaxed)), optimum
                        )

    def test_alternating_cycle_without_a_rectangle(self):
        # A six-cell cycle. Three workplaces and three homes, each workplace
        # connected to only two homes, no two rows sharing two eligible columns.
        raw = [[9, 4, 4], [4, 9, 4], [4, 4, 9]]
        sq = [[0] * 3 for _ in raw]
        score = [0, 3, 1]
        moves = optimize(raw, 0, 5000, "relative", sq, score)
        self.assertEqual(len(moves), 6)
        self.assertEqual(verify_optimum(raw, 0, 5000, "relative", sq, score, moves), 4.0)
        with self.assertRaises(ArithmeticError):
            verify_optimum(raw, 0, 5000, "relative", sq, score, [])

    def test_frozen_forecast_and_grid(self):
        p = Panel(as_of("2026-07-02"))
        old = issue(p, "ID")
        self.assertEqual(
            issue(p, "WA").id, "784f448f6c1523e0fe23218217611d4b16fe10910c1e9d164f103eab71a98a53"
        )
        self.assertNotIn("worker_changes", World().encode())
        for scale, level in [("relative", 733), ("survey", 5726)]:
            r = stress(p, "ID", scale=scale, ceiling=level)
            self.assertEqual(r["level"], level)
            self.assertGreater(r["previous"]["limiting_gain"], 0)
            self.assertFalse(stress(p, "ID", scale=scale, ceiling=level - 1)["reversal"])
            edited = World.read(r["world"])
            x = issue(p, "ID", edited)
            self.assertEqual(x.thaw()["panel"], old.thaw()["panel"])
            self.assertEqual(x.thaw()["forecast"]["action"], "wait")
            self.assertEqual(x.thaw()["world"], r["world"])
            self.assertAlmostEqual(x.thaw()["forecast"]["gain"], r["gain_after"])
            self.assertEqual(
                [t["local"] for t in x.thaw()["scenarios"]],
                [t["local"] for t in old.thaw()["scenarios"]],
            )
        with self.assertRaises(ValueError):
            World(worker_changes=[["WA", "OR", 1]])
        with self.assertRaises(ValueError):
            World(worker_changes=[["WA", "WA", 1]])
        with self.assertRaises(ValueError):
            World(graph="none", worker_changes=r["world"]["worker_changes"])
        with self.assertRaises(ValueError):
            World(worker_changes=r["world"]["worker_changes"] * 2)
