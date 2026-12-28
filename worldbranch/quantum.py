"""Small state-vector circuits and a matched-noise Bell phase experiment (classical CPU)."""

from __future__ import annotations

import cmath
import math
from dataclasses import dataclass
from statistics import fmean, stdev

from .engine import Checkpoint, fork, integer
from .world import bounded


@dataclass(frozen=True)
class Register:
    """Qubit 0 is the low bit on the right. Gates return new, normalized pure states."""

    amplitudes: tuple[complex, ...]

    def __post_init__(self):
        n = len(self.amplitudes)
        if not isinstance(self.amplitudes, tuple) or n < 2 or n > 4096 or n & (n - 1):
            raise ValueError("expected a tuple of 2**n amplitudes, 1 through 12 qubits")
        norm = math.fsum(abs(a) ** 2 for a in self.amplitudes)
        if not math.isfinite(norm) or abs(norm - 1) > 1e-9:
            raise ValueError("state norm differs from one")

    @classmethod
    def zero(cls, qubits):
        return cls((1 + 0j,) + (0j,) * ((1 << integer(qubits, "qubits", 1, 12)) - 1))

    @classmethod
    def load(cls, pairs):
        return cls(tuple(complex(real, imag) for real, imag in pairs))

    @property
    def n(self):
        return len(self.amplitudes).bit_length() - 1

    def dump(self):
        return [[v.real, v.imag] for v in self.amplitudes]

    def probs(self):
        return [abs(x) ** 2 for x in self.amplitudes]

    def sample(self, u):
        bounded(u, "uniform", 0, 1)
        if u == 1:
            raise ValueError("use a draw below 1")
        for i, p in enumerate(self.probs()):
            if u < p:
                return i
            u -= p
        return max(i for i, a in enumerate(self.amplitudes) if a)

    def gate(self, name, q, *args):
        a = list(self.amplitudes)
        mask = 1 << integer(q, "qubit", 0, self.n - 1)
        if name in ("cx", "cz", "swap"):
            if len(args) != 1:
                raise ValueError("expected a second qubit")
            t = 1 << integer(args[0], "qubit", 0, self.n - 1)
            if t == mask:
                raise ValueError("a two-qubit gate needs distinct wires")
            for i in range(len(a)):
                if not i & mask:
                    continue
                if name == "cz":
                    if i & t:
                        a[i] = -a[i]
                elif not i & t:
                    j = i ^ t if name == "cx" else i ^ mask ^ t
                    a[i], a[j] = a[j], a[i]
        else:
            r = 1 / math.sqrt(2)
            fixed = {
                "x": (0, 1, 1, 0),
                "y": (0, -1j, 1j, 0),
                "z": (1, 0, 0, -1),
                "h": (r, r, r, -r),
                "s": (1, 0, 0, 1j),
                "t": (1, 0, 0, cmath.exp(1j * math.pi / 4)),
            }
            if name in fixed and not args:
                m = fixed[name]
            elif name in ("rx", "ry", "rz") and len(args) == 1:
                angle = bounded(args[0], "angle", -1e6, 1e6) / 2
                c, s = math.cos(angle), math.sin(angle)
                m = {
                    "rx": (c, -1j * s, -1j * s, c),
                    "ry": (c, -s, s, c),
                    "rz": (c - 1j * s, 0, 0, c + 1j * s),
                }[name]
            else:
                raise ValueError("unrecognized gate or arity")
            for i in range(len(a)):
                if not i & mask:
                    j = i | mask
                    a[i], a[j] = m[0] * a[i] + m[1] * a[j], m[2] * a[i] + m[3] * a[j]
        return Register(tuple(a))

    def run(self, program):
        if not isinstance(program, (list, tuple)) or len(program) > 256:
            raise ValueError("expected at most 256 gates")
        state = self
        for g in program:
            if not isinstance(g, (list, tuple)) or not 2 <= len(g) <= 3:
                raise ValueError("expected [name, wire, optional parameter]")
            state = state.gate(*g)
        return state


def _trial(state, action, tape):
    drift = state["sigma"] * tape.normal("phase")
    flipped = tape.uniform("z") < state["dephase"]
    read = tape.uniform("measure")
    reg = Register.load(state["bell"]).gate("rz", 1, state["phase"] + drift)
    if flipped:
        reg = reg.gate("z", 1)
    if action:
        reg = reg.gate("rz", 1, -state["correction"])
    decoded = reg.run([["cx", 0, 1], ["h", 0]])
    outcome = decoded.sample(read)
    return {
        "drift": drift,
        "flipped": flipped,
        "uniform": read,
        "pass_probability": decoded.probs()[0],
        "outcome": format(outcome, "02b"),
        "loss": float(outcome != 0) + (state["fee"] if action else 0),
    }


def bell(*, phase=1.3, correction=1.3, sigma=0.3, dephase=0.08, fee=0.12, seed=1701, shots=256):
    """Conditional phase correction. An analytic check integrates over the normal drift and Z flip."""
    for name, value, max_abs in (("phase", phase, math.tau), ("correction", correction, math.tau)):
        bounded(value, name, -max_abs, max_abs)
    bounded(sigma, "sigma", 0, 4)
    bounded(dephase, "dephase", 0, 0.5)
    bounded(fee, "fee", 0, 1)
    integer(shots, "shots", 2, 8192)
    initial = Register.zero(2).run([["h", 0], ["cx", 0, 1]])
    checkpoint = Checkpoint.freeze(
        {
            "bell": initial.dump(),
            "phase": phase,
            "correction": correction,
            "dephase": dephase,
            "sigma": sigma,
            "fee": fee,
        }
    )
    run = fork(
        checkpoint, {"leave": False, "correct": True}, _trial, seed=seed, draws=shots, budget=16384
    )
    attenuation = math.exp(-sigma * sigma / 2) * (1 - 2 * dephase)
    exact = {}
    for name, angle in (("leave", phase), ("correct", phase - correction)):
        success = (1 + attenuation * math.cos(angle)) / 2
        exact[name] = {
            "pass_probability": success,
            "loss": 1 - success + (fee if name == "correct" else 0),
        }
    gains = [
        a["loss"] - b["loss"] for a, b in zip(run["branches"]["leave"], run["branches"]["correct"])
    ]
    threshold = exact["correct"]["pass_probability"] - exact["leave"]["pass_probability"]
    return {
        "label": "Conditional circuit simulation on a classical CPU",
        "original": checkpoint.thaw(),
        "exact": exact,
        "recommended": "correct" if threshold - fee > 1e-12 else "leave",
        "break_even_fee": threshold,
        "mean_gain": fmean(gains),
        "paired_se": stdev(gains) / math.sqrt(shots),
        "trace": run,
    }
