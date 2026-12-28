"""Independent two-qubit check using density matrices. Optional NumPy dependency."""

from math import pi

import numpy as np
from numpy.random import default_rng

from worldbranch.quantum import paired_noise

rng = default_rng(249)
P = {"x": np.array([[0, 1], [1, 0]]), "z": np.diag([1, -1]), "y": np.array([[0, -1j], [1j, 0]])}
IDENTITY = np.eye(2)
H = np.array([[1, 1], [1, -1]]) / 2**0.5
e0 = np.array([1, 0, 0, 0], dtype=complex)
cx = np.eye(4)[:, [0, 3, 2, 1]]
sw = np.eye(4)[:, [0, 2, 1, 3]]


def rotation(s, t):
    return np.cos(t / 2) * IDENTITY - 1j * np.sin(t / 2) * P[s]


def op(t, q):
    return np.kron(t, IDENTITY) if q else np.kron(IDENTITY, t)


def gates(gs):
    u = np.eye(4, dtype=complex)
    for g, q, *rest in gs:
        mat = (
            cx
            if g == "cx"
            else sw
            if g == "swap"
            else np.diag([1, 1, 1, -1])
            if g == "cz"
            else op(H if g == "h" else rotation(g[1], rest[0]), q)
        )
        u = mat @ u
    return u


def main():
    worst = 0
    for t in range(81):
        a, b = rng.random(2)
        q = rng.uniform(max(0, a + b - 1), min(a, b))
        p = list("xyz")[t % 3] + list("xyz")[t // 3 % 3]
        x = rng.uniform(-pi, pi, 4)
        prep = [["h", 0], ["ry", 1, float(x[0])], ["cx", 0, 1], ["rz", 1, float(x[1])]]
        dec = [
            ["swap", 0, 1],
            ["ry", 0, float(x[2])],
            ["cz", 0, 1],
            ["rx", 1, float(x[3])],
            ["h", 1],
        ]
        u = gates(prep) @ e0
        rho = np.outer(u, u.conj())
        v = gates(dec)
        wire = t % 2
        model = paired_noise(
            prepare=prep,
            decode=dec,
            wires=[wire, 1 - wire],
            errors=p,
            first=float(a),
            second=float(b),
            joint=float(q),
            draws=3,
            target=format(t % 4, "02b"),
        )
        for name, j in [("independent", a * b), ("alternative", q)]:
            for action in ["leave", "protect"]:
                mixture = np.zeros((4, 4), complex)
                for idx, pr in enumerate([1 - a - b + j, b - j, a - j, j]):
                    m0 = op(P[p[0]], wire) if idx & 2 and action == "leave" else np.eye(4)
                    m1 = op(P[p[1]], 1 - wire) if idx & 1 else np.eye(4)
                    chan = v @ m1 @ m0
                    mixture += pr * chan @ rho @ chan.conj().T
                assert abs(mixture.trace() - 1) < 1e-12
                risk = 1 - mixture[t % 4, t % 4].real
                worst = max(worst, abs(model["worlds"][name]["risk"][action] - risk))
    print(
        "81 configurations, 324 risk comparisons against explicit density matrices, maximum error",
        worst,
    )
    assert worst < 1e-12


if __name__ == "__main__":
    main()
