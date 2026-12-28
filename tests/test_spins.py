"""Analytic and circuit-level checks for the bounded Ising quench."""

import json
import math
import unittest

from worldbranch.engine import Checkpoint, Tape
from worldbranch.quantum import Register, _multiply
from worldbranch.spins import _observe, _propagator, quench


class SpinNetwork(unittest.TestCase):
    def test_saved_arithmetic(self):
        # A fused complex product could leave a residual where the separate
        # component products both round to 1. The file format uses the latter.
        e = 2.0**-27
        self.assertEqual(_multiply(complex(1 + e, 1), complex(1 - e, 1)), 2j)
        signed = Register((complex(1, -0.0), complex(-0.0, 0)))
        self.assertEqual(json.dumps(signed.dump()), json.dumps(Register.zero(1).dump()))

    def test_compiled_step_matches_individual_register_gates(self):
        # Include relative phases, entanglement, signed local fields and a ring edge.
        initial = Register.zero(4).run(
            [("h", 0), ("cx", 0, 1), ("s", 1), ("ry", 2, 0.71), ("rx", 3, -1.1)]
        )
        fields = [0.65, -0.17, 0.0, 1.2]
        edges = [[0, 1], [1, 2], [2, 3], [0, 3]]
        dt, coupling = 0.21, -1.1
        half_x = [("rx", i, -h * dt) for i, h in enumerate(fields)]
        zz = []
        for left, right in edges:
            zz.extend([("cx", left, right), ("rz", right, -2 * coupling * dt), ("cx", left, right)])
        advance = _propagator(fields, edges, coupling, dt)
        expected = actual = initial
        for _ in range(4):
            expected = expected.run(half_x + zz + half_x)
            actual = advance(actual)
            for a, b in zip(expected.amplitudes, actual.amplitudes):
                self.assertAlmostEqual(a, b, places=13)

    def test_readout_distinguishes_bell_pair_from_local_superpositions(self):
        # Both have uniform one-site probabilities. Only the Bell state is entangled.
        bell = Register.zero(2).run([("h", 0), ("cx", 0, 1)])
        product = Register.zero(2).run([("h", 0), ("s", 0), ("h", 1)])
        for state, entropy, pair, energy in ((bell, 1, 1, -0.7), (product, 0, 0, -0.3)):
            frame = _observe(state, [0.2, 0.3], [[0, 1]], 0.7, 0.0)
            self.assertEqual(frame["z"], [0.0, 0.0])
            self.assertEqual(frame["loss"], 0.5)
            self.assertAlmostEqual(frame["energy"], energy)
            self.assertAlmostEqual(frame["zz"][0][1], pair)
            self.assertAlmostEqual(frame["connected"][1][0], pair)
            for value in frame["entropy"]:
                self.assertAlmostEqual(value, entropy)

    def test_off_control_matches_independent_rotations_with_static_disorder(self):
        result = quench(sites=4, graph="off", noise=0.35, seed=29, time=2.2, steps=9)
        self.assertEqual(result["edges"], [])
        self.assertAlmostEqual(result["gain"], 0, places=13)
        fields = [0.85 + 0.35 * (2 * Tape(29).uniform("field", i) - 1) for i in range(4)]
        self.assertEqual(result["fields"], fields)
        for name, branch in result["branches"].items():
            for frame in branch["frames"]:
                t = frame["time"]
                self.assertAlmostEqual(frame["loss"], math.sin(fields[1] * t) ** 2, places=13)
                self.assertAlmostEqual(frame["energy"], 0, places=13)
                for i, h in enumerate(fields):
                    sign = -1 if name == "flip" and i == 0 else 1
                    self.assertAlmostEqual(frame["z"][i], sign * math.cos(2 * h * t), places=13)
                    self.assertAlmostEqual(frame["entropy"][i], 0, places=12)
                    for j in range(i):
                        self.assertAlmostEqual(frame["connected"][i][j], 0, places=13)
        self.assertLess(result["convergence"]["max_z_change"], 1e-12)
        self.assertEqual(result["convergence"]["loss_split_bound"], 0)

    def test_two_site_closed_form_and_single_ring_edge(self):
        # The symmetric Bell states mix at frequency sqrt(J**2 + 4*h**2).
        # The antisymmetric even state only acquires a phase exp(i*J*t).
        j, h = 1.2, 0.8
        result = quench(sites=2, graph="ring", coupling=j, field=h, time=1.2, steps=48)
        self.assertEqual(result["edges"], [[0, 1]])
        omega = math.hypot(j, 2 * h)
        for frame in result["branches"]["leave"]["frames"]:
            t = frame["time"]
            z = math.cos(omega * t) * math.cos(j * t)
            z += j / omega * math.sin(omega * t) * math.sin(j * t)
            zz = 1 - (2 * h / omega * math.sin(omega * t)) ** 2
            self.assertAlmostEqual(frame["z"][1], z, delta=2e-4)
            self.assertAlmostEqual(frame["zz"][0][1], zz, delta=2e-4)
            self.assertAlmostEqual(frame["energy"], -j, delta=2e-4)
            self.assertAlmostEqual(frame["loss"], (1 - z) / 2, delta=1e-4)
            self.assertLess(
                abs(frame["loss"] - (1 - z) / 2), result["convergence"]["loss_split_bound"]
            )

    def test_no_field_or_zero_time_preserves_the_post_pulse_basis_state(self):
        for setting in ({"field": 0.0}, {"time": 0.0}):
            result = quench(sites=4, graph="ring", steps=4, **setting)
            self.assertEqual(result["edges"], [[0, 1], [1, 2], [2, 3], [0, 3]])
            for name, branch in result["branches"].items():
                for frame in branch["frames"]:
                    self.assertEqual(frame["z"], [-1 if name == "flip" else 1, 1, 1, 1])
                    self.assertEqual(frame["energy"], 0 if name == "flip" else -4)
                    self.assertEqual(frame["entropy"], [0.0] * 4)
                    self.assertEqual(frame["loss"], 0)

    def test_shared_checkpoint_reproducibility_and_loss_direction(self):
        options = {"sites": 4, "seed": 83, "noise": 0.22, "steps": 8}
        result = quench(**options)
        self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), quench(**options))
        checkpoint = Checkpoint.freeze(
            {
                "initial": Register.zero(4).dump(),
                "parameters": result["parameters"],
                "fields": result["fields"],
                "edges": result["edges"],
            }
        )
        self.assertEqual(result["checkpoint_id"], checkpoint.id)
        changed = quench(**{**options, "seed": 84})
        self.assertNotEqual(result["checkpoint_id"], changed["checkpoint_id"])
        self.assertNotEqual(result["fields"], changed["fields"])
        self.assertEqual(result["target"], {"site": 1, "bit": 0})
        leave, flip = (result["branches"][name] for name in ("leave", "flip"))
        for branch in (leave, flip):
            self.assertEqual([f["time"] for f in branch["frames"]], [i / 4 for i in range(9)])
            self.assertEqual(branch["loss"], branch["frames"][-1]["loss"])
        self.assertEqual(result["gain"], leave["loss"] - flip["loss"])
        self.assertGreater(abs(result["gain"]), 0.001)

    def test_refinement_compares_both_branches_on_the_same_time_grid(self):
        coarse = quench(steps=16)
        default = quench()
        metrics = default["convergence"]
        self.assertEqual((metrics["steps"], metrics["fine_steps"]), (32, 64))
        self.assertEqual(metrics["coarse_gain"], coarse["gain"])
        self.assertEqual(metrics["gain_change"], abs(default["gain"] - coarse["gain"]))
        self.assertLess(metrics["max_norm_error"], 1e-11)
        for metric in ("max_z_change", "max_loss_change", "max_energy_drift"):
            self.assertLess(metrics[metric], coarse["convergence"][metric] / 3)
        self.assertLess(default["gain"], -0.04)
        self.assertLess(metrics["max_loss_change"], 0.001)
        self.assertLess(metrics["gain_change"], 0.001)
        for name, branch in default["branches"].items():
            self.assertEqual(branch["coarse_loss"], coarse["branches"][name]["loss"])
            self.assertEqual(len(branch["frames"]), 33)
            for frame in branch["frames"]:
                self.assertTrue(all(0 <= v <= 1 for v in frame["entropy"]))
                self.assertTrue(0 <= frame["loss"] <= 1)
                self.assertAlmostEqual(frame["loss"], (1 - frame["z"][1]) / 2)

    def test_gain_bound_shrinks_under_refinement_and_flags_strong_fields(self):
        coarse = quench(steps=16)["convergence"]
        fine = quench()["convergence"]
        self.assertAlmostEqual(fine["gain_split_bound"], 2 * fine["loss_split_bound"])
        self.assertAlmostEqual(fine["gain_split_bound"], coarse["gain_split_bound"] / 4)
        self.assertLess(fine["gain_interval"][1], 0)
        # Even when the two sampled grids give positive gain, a large step
        # can leave the direction unresolved by the analytic estimate.
        stress = quench(sites=3, graph="ring", coupling=2, field=2, time=5)
        self.assertGreater(stress["gain"], 0)
        self.assertGreater(stress["convergence"]["coarse_gain"], 0)
        self.assertEqual(stress["convergence"]["gain_interval"], [-1.0, 1.0])

    def test_guards_apply_before_allocation(self):
        for key, bad in {
            "sites": (1, 9, 2.0, True),
            "graph": ("unknown", None, []),
            "time": (-0.1, 5.1, float("nan"), True),
            "field": (-0.01, 3, 10**400, float("inf")),
            "coupling": (-3, 3, "1.0"),
            "steps": (0, 3, 97, 32.5),
            "noise": (-0.01, 0.6, None),
            "seed": (-1, 2**31, False),
        }.items():
            for value in bad:
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    quench(**{key: value})
        extreme = quench(
            sites=8, graph="ring", time=5, field=2, coupling=-2, noise=0.5, seed=2**31 - 1, steps=4
        )
        self.assertEqual(len(extreme["fields"]), 8)
        self.assertLess(extreme["convergence"]["max_norm_error"], 1e-11)
        self.assertGreater(extreme["convergence"]["max_z_change"], 0.1)


if __name__ == "__main__":
    unittest.main()
