import sqlite3
import unittest
from dataclasses import replace
from math import fsum, pi
from pathlib import Path

from worldbranch import (
    Checkpoint,
    History,
    Ledger,
    Panel,
    Tape,
    World,
    analyze,
    as_of,
    cycle,
    fork,
    issue,
    releases,
    replay,
    score,
)
from worldbranch.archive import Origin, instant
from worldbranch.geo import STATES
from worldbranch.quantum import Register, bell
from worldbranch.receipts import inspect_open
from worldbranch.server import dispatch
from worldbranch.world import Contract, flows, routing

ROOT = Path(__file__).resolve().parents[1]


class Core(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = list(releases())
        cls.wa = Panel(as_of("2026-07-02"))
        cls.nh = Panel(as_of("2026-12-23"))

    def test_calendars_and_gaps(self):
        self.assertEqual(len(self.rows), 149)
        self.assertEqual(len(list(releases("2024-01-04T13:29:59Z"))), 0)
        for dt, doc in [
            ("2024-05-30T12:29:59Z", "20241048"),
            ("2024-05-30T08:30:00-04:00", "20241084"),
            ("2025-11-01", "20251483"),
            ("2026-12-23T13:29:59+00:00", "20261879"),
        ]:
            self.assertEqual(as_of(dt).current.document, doc)
        with self.assertRaises(ValueError):
            instant("2025-06-30T13:29:59")
        gap = as_of("2025-11-20")
        self.assertGreater((gap.current.week - gap.pairs[-1][1].week).days, 7)
        self.assertEqual(cycle("2025-09-25", "WA")["status"], "open")
        self.assertEqual(cycle("2026-12-23", "NH")["status"], "open")
        self.assertEqual(
            cycle("2026-07-02", "WA", through="2026-07-09T12:29:59Z")["status"], "open"
        )

    def test_no_lookahead(self):
        h = History()
        for r in self.rows:
            if r.at > self.wa.origin.current.at:
                break
            h.observe(r)
        snap = h.freeze()
        first = issue(snap, "WA")
        fake = replace(r, prior=(500,) * 51)
        with self.assertRaises(ValueError):
            Origin(snap.current, (*snap.pairs, (snap.current, fake)))
        h.observe(fake)
        self.assertEqual(first.id, issue(self.wa, "WA").id)
        self.assertNotEqual(first.id, issue(h.freeze(), "WA").id)
        with self.assertRaises(ValueError):
            h.observe(fake)

    def test_conservation(self):
        for graph in ("none", "acs15", "acs20", "shuffle"):
            matrix = routing(graph)
            for i, row in enumerate(matrix):
                self.assertAlmostEqual(sum(row), 1)
                if graph == "shuffle":
                    self.assertEqual(sorted(row), sorted(routing()[i]))
                    self.assertEqual(row[i], routing()[i][i])
            for p in (self.nh, self.wa):
                w = World(graph=graph)
                d = p.move(w)
                self.assertAlmostEqual(fsum(d), 0)
                for i, state in enumerate(STATES):
                    self.assertAlmostEqual(d[i], fsum(e["impact"] for e in p.effects(state, w)))
                    self.assertGreaterEqual(min(p.sample(state, w, shifts=d)), 0)
                for h in range(26):
                    self.assertAlmostEqual(
                        fsum(r[h] for r in p.local), fsum(r[h] + x for r, x in zip(p.local, d))
                    )
        self.assertNotEqual(routing("shuffle", 7), routing("shuffle", 8))
        self.assertTrue(issue(self.nh, "MS").thaw()["zero_fallback"])
        self.assertEqual(sum(sum(r) for r in flows()[2]), 153579419)

    def test_world_validation(self):
        for k in (
            {"graph": "x"},
            {"edges": [["NY", "NY", 0]]},
            {"strength": float("nan")},
            {"price_cents": True},
            {"price_cents": 1203},
            {"seed": -1},
            {"edges": [["OH", "IL", 1]] * 2},
            {"strength": -1},
            {"edges": [["OH", "IL", 2]]},
            {"unknown": 5},
        ):
            with self.subTest(k=k), self.assertRaises(ValueError):
                World.read(k)

    def test_economic_boundary(self):
        c = Contract(10, 3, 2, 3)
        self.assertEqual(c.cutoff, 13)
        self.assertEqual(c.cost(12, False), c.cost(12, True))
        self.assertEqual(c.forecast([12])["action"], "wait")
        self.assertEqual(c.forecast([13])["action"], "reserve")
        self.assertEqual(Contract(20, 10, 1, 2).switch([0, 40]), 20)
        for i, s in enumerate(STATES):
            y = self.wa.local[i]
            c = self.wa.contract(s)
            x = c.switch(y)
            g = lambda val: fsum(c.gain(t + val) for t in y)
            self.assertAlmostEqual(g(x), 0, places=5)
            self.assertLessEqual(g(x - 0.01), 1e-6)
            self.assertGreater(g(x + 0.01), 1e-6)

    def test_real_reversal(self):
        x = analyze(self.wa, "WA")
        self.assertEqual(x["challenge"]["alternative"], "acs15")
        self.assertEqual(x["checkpoint"]["forecast"]["action"], "wait")
        self.assertAlmostEqual(x["challenge"]["worlds"]["acs15"]["gain"], 7.30193, 4)
        old = issue(self.wa, "WA", World(graph="acs15")).thaw()
        self.assertEqual(x["checkpoint"]["panel"], old["panel"])
        self.assertEqual(x["checkpoint"]["terms"], old["terms"])
        nh = analyze(self.nh, "NH")
        delete = nh["challenge"]["deletion"]
        self.assertEqual(delete["remove"], [["MA", "NH", 0.0]])
        new = issue(self.nh, "NH", World(edges=delete["remove"])).thaw()
        self.assertEqual(new["forecast"]["action"], "wait")
        self.assertEqual(nh["checkpoint"]["forecast"]["action"], "reserve")
        self.assertAlmostEqual(nh["challenge"]["strength_break_even"], 0.699193, 5)
        self.assertEqual(nh["challenge"]["observation"]["work"], "MA")

    def test_shocks_and_costs(self):
        lock = issue(self.wa, "WA")
        a = replay(lock)
        self.assertEqual(a, replay(lock))
        self.assertAlmostEqual(a["gain"], lock.thaw()["forecast"]["gain"])
        b = a["trace"]["branches"]
        self.assertEqual(len({v["week"] for v in b["wait"]}), 26)
        for x, y in zip(b["wait"], b["reserve"]):
            self.assertEqual((x["demand"], x["week"]), (y["demand"], y["week"]))
            for r in (x, y):
                self.assertAlmostEqual(r["regular"] + r["used"] + r["rush"], r["demand"])
                self.assertAlmostEqual(r["used"] + r["idle"], r["reserved"])
        with self.assertRaises(ValueError):
            replay(lock, budget=51)

    def test_order_atomic_retry(self):
        lock = issue(self.wa, "WA")
        r = next(r for r in self.rows if r.document == "20261188")
        key = "2026-06-27/WA"
        with Ledger() as book:
            original = book.register(lock)
            self.assertEqual(original, book.register(lock))
            with self.assertRaises(ValueError):
                book.register(issue(self.wa, "WA", World(graph="none")))
            book.db.execute(
                "CREATE TRIGGER fail BEFORE INSERT ON events WHEN NEW.kind='ingest' BEGIN SELECT RAISE(ABORT,'stop'); END"
            )
            with self.assertRaises(sqlite3.IntegrityError):
                book.ingest(r)
            self.assertEqual(len(book.events()), 1)
            book.db.execute("DROP TRIGGER fail")
            self.assertEqual(book.ingest(r), [key])
            self.assertEqual(book.ingest(r), [key])
            self.assertEqual([e["kind"] for e in book.events()], ["issue", "score", "ingest"])
            self.assertEqual(book.lookup(key)["settlement"]["result"], score(lock, 5671))
            self.assertEqual(book.audit()["scored"], 1)
            with self.assertRaises(ValueError):
                book.register(issue(self.wa, "TN"))
            with self.assertRaises(ValueError):
                book.ingest(replace(r, prior=(1,) * 51))
            with self.assertRaises(sqlite3.IntegrityError):
                book.db.execute("UPDATE events SET id='bad'")

    def test_publication(self):
        x = inspect_open(ROOT / "results/open-2026-12-23.jsonl")
        self.assertEqual(
            x["head"], "4b0d7db9f2ce300f6cd9f8f62ca5037b563445936363f6e8e411236b2e1023c4"
        )
        self.assertEqual(x["status"], "open")
        self.assertEqual(x["locked"], 51)
        with Ledger() as book, self.assertRaises(ValueError):
            book.register(issue(self.wa, "NH"), prospective=True)

    def test_api(self):
        req = {"date": "2026-07-02", "state": "WA"}
        decision = dispatch("run", req)
        self.assertNotIn("observed", decision["checkpoint"])
        self.assertEqual(len(dispatch("portfolio", req)), 51)
        with self.assertRaises(ValueError):
            dispatch("settle", req)
        req["id"] = decision["id"]
        self.assertEqual(dispatch("settle", req)["order"], ["issue", "score", "ingest"])
        self.assertNotIn("5,671", dispatch("report", req)["text"])
        self.assertIn("5,671", dispatch("report", dict(req, reveal=True))["text"])

    def test_fork_order(self):
        baseline = Checkpoint.freeze({"stuff": []})

        def work(state, action, tape):
            state["stuff"].append(action)
            if action:
                tape.normal("unused")
            return (len(state["stuff"]), tape.uniform("weather"))

        r = fork(baseline, {"a": True, "b": False}, work, seed=17, draws=200, budget=400)
        self.assertEqual(r["branches"]["a"], r["branches"]["b"])
        self.assertEqual(baseline.thaw(), {"stuff": []})
        self.assertEqual(r["branches"]["a"][7][1], Tape(17, 7).uniform("weather"))
        with self.assertRaises(ValueError):
            Checkpoint("{}", baseline.id)
        with self.assertRaises(ValueError):
            fork(baseline, {"a": True}, work, seed=1, draws=5, budget=4)


class Quantum(unittest.TestCase):
    def test_entangled(self):
        reg = Register.zero(2).run([["h", 0], ["cx", 0, 1]])
        self.assertAlmostEqual(reg.probs()[0], 0.5)
        self.assertAlmostEqual(reg.probs()[3], 0.5)
        self.assertEqual(reg.probs()[1:3], [0.0, 0.0])
        self.assertAlmostEqual(reg.run([["cx", 0, 1], ["h", 0]]).probs()[0], 1.0)
        self.assertEqual(Register.load(reg.dump()), reg)
        self.assertEqual(Register.zero(2).run([["x", 0], ["swap", 0, 1]]).sample(0.5), 2)
        for gate in ["rx", "ry", "rz"]:
            self.assertAlmostEqual(reg.gate(gate, 0, pi).gate(gate, 0, -pi).probs()[3], 0.5)
        for prog in [[["x", 2]], [["h", -1]], [["cx", 0, 0]], [["invalid", 1]]]:
            with self.assertRaises(ValueError):
                reg.run(prog)
        with self.assertRaises(ValueError):
            Register.zero(13)

    def test_matched(self):
        r = bell(phase=pi, correction=pi, sigma=0, dephase=0, fee=0.25, shots=8)
        self.assertEqual(r["mean_gain"], 0.75)
        self.assertEqual(r["recommended"], "correct")
        noisy = bell(dephase=0.5, shots=16)
        self.assertEqual(noisy["recommended"], "leave")
        self.assertEqual(noisy["break_even_fee"], 0)
        for x, y in zip(*noisy["trace"]["branches"].values()):
            self.assertTrue(all(x[k] == y[k] for k in ("drift", "uniform", "flipped")))
