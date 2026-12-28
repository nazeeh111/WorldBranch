import unittest

from worldbranch import Panel, as_of
from worldbranch.geo import STATES
from worldbranch.pool import clear, demand, margins, routes, simulate
from worldbranch.rewire import exchange, replay_exchange


class Interaction(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = Panel(as_of("2026-07-02"))

    def test_single_rectangle(self):
        x = exchange(self.p, "ID")
        self.assertEqual(x["workers_per_cell"], 446)
        self.assertEqual(
            x["cells"][0], {"work": "WA", "home": "ID", "before": 19942, "after": 20388}
        )
        self.assertGreater(x["one_less_gain"], 0)
        self.assertLess(x["gain_after"], 0)
        self.assertAlmostEqual(replay_exchange(self.p, x)["gain"], x["gain_after"])
        x["cells"][0]["after"] += 1
        with self.assertRaises(ValueError):
            replay_exchange(self.p, x)

    def test_clearing(self):
        contracts = [self.p.contract(s) for s in STATES]
        edge_order = routes("acs20", 1701)
        for y in demand(self.p)[::6]:
            g = margins(contracts, y, edge_order)
            wait = clear(contracts, y, edge_order)
            for idx, s in enumerate(STATES):
                reserve = clear(contracts, y, edge_order, reserve=s)
                self.assertAlmostEqual(sum(reserve["sent"]), sum(reserve["received"]))
                self.assertAlmostEqual(reserve["total"], sum(reserve["costs"]))
                self.assertAlmostEqual(g[idx], wait["costs"][idx] - reserve["costs"][idx])
                self.assertLessEqual(g[idx], contracts[idx].gain(y[idx]) + 1e-7)
        with self.assertRaises(ValueError):
            clear(contracts, y, edge_order, price=50)

    def test_matched(self):
        off = simulate(self.p, "WA", graph="none")
        on = simulate(self.p, "WA")
        self.assertEqual(on["workload_id"], off["workload_id"])
        self.assertAlmostEqual(off["individual_effect"], on["without_exchange"])
        self.assertAlmostEqual(on["individual_effect"] + on["others_gain"], on["system_gain"])
