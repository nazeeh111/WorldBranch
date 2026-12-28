"""Inventory, replay and budget checks for user-defined simulation steps."""

import json
import unittest
from dataclasses import asdict

from worldbranch.archive import releases
from worldbranch.engine import Checkpoint, Tape, canonical, digest, fork
from worldbranch.geo import STATES
from worldbranch.simulation import Simulation, Tick


def depot(state, switch, clock):
    """Two shops compete for the same daily production. Unfilled orders wait."""
    if switch:
        clock.normal("dock", "inspection")  # Must not shift any other shocks.
    supply = 4 + clock.index(2, "factory", "production")
    orders = {shop: 3 + clock.index(2, shop, "orders") for shop in state["waiting"]}
    state["stock"] += supply
    shipped = {}
    priority = ("west", "east") if switch and clock.tick >= 4 else ("east", "west")
    for shop in priority:
        needed = state["waiting"][shop] + orders[shop]
        shipped[shop] = min(needed, state["stock"])
        state["stock"] -= shipped[shop]
        state["waiting"][shop] = needed - shipped[shop]
    return {"supply": supply, "orders": orders, "shipped": shipped}


def opening():
    return {"stock": 0, "waiting": {"east": 0, "west": 0}}


class Timelines(unittest.TestCase):
    def setUp(self):
        self.sim = Simulation(depot, model="depot/1")
        self.root = self.sim.start(opening(), seed=11, trial=8)

    def test_pairing_divergence_and_conservation(self):
        prefix = self.sim.run(self.root, False, steps=2)
        actions = {"keep": False, "switch": True, "copy": False}
        split = self.sim.fork(prefix.checkpoint, actions, steps=4, budget=12, baseline="keep")
        self.assertEqual((split.calls, split.saved_calls), (12, 4))
        self.assertEqual(prefix.calls + split.calls + split.saved_calls, 3 * 6)
        self.assertGreaterEqual(
            split.elapsed_ns, sum(r.elapsed_ns for r in split.branches.values())
        )
        self.assertEqual(split.first_divergence, {"keep": None, "copy": None, "switch": 4})
        self.assertEqual(split.branches["copy"], split.branches["keep"])
        reversed_split = self.sim.fork(
            prefix.checkpoint, dict(reversed(actions.items())), steps=4, baseline="keep"
        )
        self.assertEqual(split, reversed_split)
        self.assertEqual(split.id, reversed_split.id)
        runs = split.branches
        self.assertGreater(
            runs["switch"].state["waiting"]["east"], runs["keep"].state["waiting"]["east"]
        )
        for run in runs.values():
            waiting, stock = opening()["waiting"], 0
            for event in prefix.events + run.events:
                obs, tick = event["observation"], event["tick"]
                stock += obs["supply"] - sum(obs["shipped"].values())
                self.assertGreaterEqual(stock, 0)
                for shop in waiting:
                    self.assertEqual(
                        obs["orders"][shop], 3 + Tape(11, 8).index(2, tick, shop, "orders")
                    )
                    waiting[shop] += obs["orders"][shop] - obs["shipped"][shop]
                    self.assertGreaterEqual(waiting[shop], 0)
                self.assertEqual(event["state_id"], digest({"stock": stock, "waiting": waiting}))
            self.assertEqual(run.state, {"stock": stock, "waiting": waiting})
        self.assertEqual(self.root.thaw()["state"], opening())

    def test_replay_published_counts_with_hypothetical_spare_capacity(self):
        # Each tick consumes one release. These capacity limits are illustrative.
        wa, ore = STATES.index("WA"), STATES.index("OR")
        loads = tuple((r.document, r.advance[wa], r.advance[ore]) for r in releases("2024-02-08"))

        def service(queue, share, clock):
            document, arrivals_wa, arrivals_or = loads[clock.tick - 1]
            waiting = max(0, queue["WA"] + arrivals_wa - 7000)
            balance = queue["OR"] + arrivals_or - 6000
            moved = min(waiting, max(0, -balance)) if share else 0
            queue["WA"] = waiting - moved
            queue["OR"] = max(0, balance)
            return {"document": document, "moved": moved}

        sim = Simulation(service, model="capacity/1/" + digest(loads))
        root = sim.start({"WA": 0, "OR": 0}, seed=0)
        prefix = sim.run(root, False, steps=3)
        self.assertEqual(prefix.state, {"WA": 1515, "OR": 76})
        split = sim.fork(prefix.checkpoint, {"local": False, "share": True}, steps=3)
        self.assertEqual(split.first_divergence, {"local": None, "share": 4})
        self.assertEqual(
            split.branches["share"].events[0]["observation"],
            {"document": "20240127", "moved": 1134},
        )
        self.assertEqual(split.branches["local"].state, {"WA": 565, "OR": 2010})
        self.assertEqual(split.branches["share"].state, {"WA": 0, "OR": 2010})

    def test_reload_and_resume_matches_continuous_run_at_every_boundary(self):
        full = self.sim.run(self.root, True, steps=8)
        for cut in range(1, 8):
            prefix = self.sim.run(self.root, True, steps=cut)
            saved = json.dumps(asdict(prefix.checkpoint))
            new_sim = Simulation(depot, model="depot/1")
            restored = Checkpoint(**json.loads(saved))
            resumed = new_sim.run(restored, True, steps=8 - cut)
            self.assertEqual(full.events, prefix.events + resumed.events)
            self.assertEqual(full.checkpoint, resumed.checkpoint)
            self.assertEqual(full.id, resumed.id)
            self.assertEqual(resumed.events[0]["tick"], cut + 1)
            self.assertEqual(
                self.sim.fork(restored, {"a": True}, steps=8 - cut).branches["a"], resumed
            )

    def test_composes_with_engine_trials(self):
        def kernel(state, switch, tape):
            root = self.sim.start(state, seed=tape.seed, trial=tape.trial)
            run = self.sim.run(root, switch, steps=4)
            return [e["observation"]["orders"] for e in run.events]

        result = fork(
            Checkpoint.freeze(opening()), {"a": False, "b": True}, kernel, seed=5, draws=7
        )
        trials = result["branches"]["a"]
        self.assertEqual(trials, result["branches"]["b"])
        self.assertGreater(len(set(map(canonical, trials))), 1)

    def test_action_and_observation_are_private_each_tick(self):
        leaked = []

        def remember(state, action, clock):
            state["memory"].append(action.pop())
            leaked.append(state["memory"])
            return {"memory": state["memory"]}

        sim = Simulation(remember, "remember")
        initial = {"memory": []}
        action = [2]
        root = sim.start(initial, seed=7)
        initial["memory"].append(3)
        split = sim.fork(root, {"a": action, "b": action}, steps=2)
        a, b = split.branches.values()
        leaked[0].append(4)
        a.state["memory"].clear()
        a.events[0]["observation"]["memory"].append(5)
        self.assertEqual(a.state, {"memory": [2, 2]})
        self.assertEqual(a.events[0]["observation"], {"memory": [2]})
        self.assertEqual(a, b)
        self.assertEqual(action, [2])

    def test_distinguish_observation_state_and_policy_changes(self):
        def update(state, action, clock):
            state["x"] = action[0]
            return {"reported": action[1]}

        sim = Simulation(update, "visibility")
        root = sim.start({}, seed=1)
        actions = {"same": [0, 0], "hidden": [1, 0], "seen": [0, False], "idle": [0, 0, 0]}
        split = sim.fork(root, actions, steps=1, baseline="same")
        self.assertEqual(
            split.first_divergence, {"same": None, "hidden": 1, "seen": 1, "idle": None}
        )
        self.assertNotEqual(split.branches["same"].id, split.branches["idle"].id)

    def test_invalid_request_cannot_start_a_partial_branch(self):
        calls = []
        sim = Simulation(lambda *args: calls.append(1) or {}, model="depot/1")
        args = {"checkpoint": self.root, "actions": {"keep": False, "switch": True}, "steps": 2}
        for invalid in (
            {"steps": 0},
            {"steps": True},
            {"steps": 2.5},
            {"budget": 3},
            {"budget": False},
            {"baseline": "absent"},
            {"actions": {}},
            {"actions": {" ": None}},
            {"actions": {"a": 1, "z": float("nan")}},
            {"checkpoint": Checkpoint.freeze(opening())},
            {"checkpoint": Checkpoint.freeze({**self.root.thaw(), "model": "different"})},
            {"checkpoint": Checkpoint.freeze({**self.root.thaw(), "tick": 1})},
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                sim.fork(**{**args, **invalid})
        self.assertEqual(calls, [])

    def test_history_byte_limit_counts_whole_split_and_utf8(self):
        def observe(state, action, clock):
            return {"marker": "é"}

        sim = Simulation(observe, "sizes")
        root = sim.start({"hidden": "x" * 10_000}, seed=1)
        (event,) = sim.run(root, steps=1).events
        self.assertNotIn("hidden", event)
        exact = 2 * len(canonical(event).encode())
        for budget in (exact, exact - 1):
            sim = Simulation(observe, "sizes", history_bytes=budget)
            if budget == exact:
                self.assertEqual(sim.fork(root, {"a": 0, "b": 1}, steps=1).calls, 2)
            else:
                with self.assertRaisesRegex(ValueError, "history"):
                    sim.fork(root, {"a": 0, "b": 1}, steps=1)

    def test_invalid_step_leaves_checkpoint_reusable(self):
        def invalid(state, action, clock):
            state["stock"] = float("nan")
            return {}

        broken = Simulation(invalid, "depot/1")
        with self.assertRaises(ValueError):
            broken.run(self.root, steps=1)
        self.assertEqual(self.root.thaw()["state"], opening())
        expected = self.sim.run(self.sim.start(opening(), seed=11, trial=8), False, steps=4)
        self.assertEqual(self.sim.run(self.root, False, steps=4), expected)

    def test_rejected_callbacks_and_shock_names(self):
        with self.assertRaises(TypeError):
            Simulation("run this", model="invalid")
        for value in (None, [], {"value": float("inf")}):
            sim = Simulation(lambda state, action, clock: action, model="depot/1")
            with self.assertRaises((ValueError, TypeError)):
                sim.run(self.root, value, steps=1)
        clock = Tick(3, Tape(11, 8))
        self.assertEqual(clock.uniform("west", "order"), clock.tape.uniform(3, "west", "order"))
        self.assertEqual(clock.normal("west", "order"), clock.tape.normal(3, "west", "order"))
        for names in (("", "order"), ("shop", " "), ("shop", None), (3, 4)):
            with self.assertRaises(ValueError):
                clock.uniform(*names)
