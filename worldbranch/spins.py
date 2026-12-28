"""A small, closed transverse-field Ising network on a classical CPU.

The register uses 2**sites complex amplitudes. The integration cost grows as
steps * (sites + edges) * 2**sites and reading all pairs costs sites**2 per
amplitude per frame. Keep this demonstration at 2–8 sites. It describes a
pure state, static field disorder and ideal gates. It does not model baths,
readout errors or hardware calibration.

With hbar = 1 the Hamiltonian after the pulse is
H = -coupling * sum_edges Z_i Z_j - sum_i fields[i] X_i.
Use short steps relative to both inverse field and inverse coupling scales.
Comparing two step sizes measures sensitivity. A separate analytic bound
covers the target probability and gain in ideal arithmetic. Increase steps
or reduce time if the displayed observables move appreciably.
"""

from __future__ import annotations

import math
from functools import lru_cache, reduce

from .engine import Checkpoint, Tape, fork, integer
from .quantum import Register, _multiply
from .world import bounded


@lru_cache(maxsize=7)
def _wire_pairs(sites):
    """For each wire, pair basis indices that differ only at that bit."""
    return tuple(
        tuple((k, k | 1 << i) for k in range(1 << sites) if not k & (1 << i)) for i in range(sites)
    )


@lru_cache(maxsize=7)
def _opposite(sites):
    """Indices with opposite Z outcomes for each distinct pair of sites."""
    return tuple(
        (i, j, tuple(k for k in range(1 << sites) if ((k >> i) ^ (k >> j)) & 1))
        for i in range(sites)
        for j in range(i)
    )


def _propagator(fields, edges, coupling, dt):
    """Compile a symmetric step once. Apply its gates in-place on a private buffer."""
    sites = len(fields)
    # Rx(theta) = exp(-i theta X/2). Its two columns are (c, s) and (s, c).
    # Read the coefficients from Register so all wires use the same convention.
    half = []
    for h, pairs in zip(fields, _wire_pairs(sites)):
        if h and dt:
            c, s = Register.zero(1).gate("rx", 0, -h * dt).amplitudes
            half.append((pairs, c.real, s.imag))

    phases = ()
    if edges and coupling and dt:
        # CNOT conjugates Z on its target into Z_i Z_j. Equal bits get this
        # phase, unequal bits its conjugate. Fuse the commuting diagonal gates.
        zz = [("cx", 0, 1), ("rz", 1, -2 * coupling * dt), ("cx", 0, 1)]
        equal = Register.zero(2).run(zz).amplitudes[0]
        opposite = equal.conjugate()
        phases = tuple(
            reduce(
                _multiply,
                (opposite if ((k >> i) ^ (k >> j)) & 1 else equal for i, j in edges),
                1 + 0j,
            )
            for k in range(1 << sites)
        )

    def rotate(values):
        for pairs, c, s in half:
            for i, j in pairs:
                a, b = values[i], values[j]
                # Here c is real and the off-diagonal element is i times s.
                values[i] = complex(c * a.real - s * b.imag, c * a.imag + s * b.real)
                values[j] = complex(c * b.real - s * a.imag, c * b.imag + s * a.real)

    def advance(state):
        values = list(state.amplitudes)
        rotate(values)
        for k, phase in enumerate(phases):
            values[k] = _multiply(values[k], phase)
        rotate(values)
        return Register(tuple(values))

    return advance


def _entropy(x, y, z):
    """The reduced qubit has eigenvalues (1 ± length of its Bloch vector)/2."""
    smaller = max(0.0, (1 - math.hypot(x, y, z)) / 2)
    if smaller == 0:
        return 0.0
    return -smaller * math.log2(smaller) - (1 - smaller) * math.log2(1 - smaller)


def _observe(state, fields, edges, coupling, time):
    """Read expectations without measuring or disturbing the state."""
    amplitudes = state.amplitudes
    probs = state.probs()
    norm = math.fsum(probs)
    x, z, entropy, down = [], [], [], []
    for pairs in _wire_pairs(state.n):
        p = math.fsum(probs[j] for _, j in pairs) / norm
        down.append(p)
        z.append(1 - 2 * p)
        # The imaginary coherence matters for entropy even if <X> is zero.
        products = [_multiply(amplitudes[i].conjugate(), amplitudes[j]) for i, j in pairs]
        x.append(2 * math.fsum(a.real for a in products) / norm)
        y = 2 * math.fsum(a.imag for a in products) / norm
        entropy.append(_entropy(x[-1], y, z[-1]))

    zz = [[1.0] * state.n for _ in range(state.n)]
    for i, j, indices in _opposite(state.n):
        different = math.fsum(probs[k] for k in indices)
        zz[i][j] = zz[j][i] = 1 - 2 * different / norm
    connected = [[pair - z[i] * z[j] for j, pair in enumerate(row)] for i, row in enumerate(zz)]
    energy = -coupling * math.fsum(zz[i][j] for i, j in edges) - math.fsum(
        h * m for h, m in zip(fields, x)
    )
    return {
        "time": time,
        "z": z,
        "x": x,
        "zz": zz,
        "connected": connected,
        "entropy": entropy,
        "energy": energy,
        "loss": down[1],
        "norm_error": abs(norm - 1),
    }


def _branch(snapshot, flip, _tape):
    """Start both integrations at the same post-intervention state."""
    initial = Register.load(snapshot["initial"])
    coarse = fine = initial.gate("x", 0) if flip else initial
    parameters = snapshot["parameters"]
    steps, time = parameters["steps"], parameters["time"]
    model = snapshot["fields"], snapshot["edges"], parameters["coupling"]
    full_step = _propagator(*model, time / steps)
    half_step = _propagator(*model, time / (2 * steps))
    first = low = _observe(fine, *model, 0.0)
    frames = [first]
    changes = {
        "max_loss_change": 0.0,
        "max_z_change": 0.0,
        "max_entropy_change": 0.0,
        "max_connected_change": 0.0,
        "max_energy_drift": 0.0,
        "max_norm_error": first["norm_error"],
    }
    for i in range(1, steps + 1):
        coarse = full_step(coarse)
        fine = half_step(half_step(fine))
        t = time * (i / steps)
        low = _observe(coarse, *model, t)
        high = _observe(fine, *model, t)
        frames.append(high)
        differences = {
            "max_loss_change": abs(low["loss"] - high["loss"]),
            "max_z_change": max(abs(a - b) for a, b in zip(low["z"], high["z"])),
            "max_entropy_change": max(abs(a - b) for a, b in zip(low["entropy"], high["entropy"])),
            "max_connected_change": max(
                abs(a - b)
                for row, other in zip(low["connected"], high["connected"])
                for a, b in zip(row, other)
            ),
            "max_energy_drift": abs(high["energy"] - first["energy"]),
            "max_norm_error": high["norm_error"],
        }
        for key, value in differences.items():
            changes[key] = max(changes[key], value)
    return {
        "frames": frames,
        "loss": frames[-1]["loss"],
        "coarse_loss": low["loss"],
        "diagnostics": changes,
    }


def _split_bound(fields, edges, coupling, time, steps):
    """Upper bound on the probability error from splitting in exact arithmetic.

    Let A = i sum h_i X_i, B = i J sum Z_i Z_j and C = [A, B]. The defect
    S' S^-1 - A - B for S(s) = exp(s A/2) exp(s B) exp(s A/2), conjugated
    by exp(-s A/2), is the integral from u = 0 to s/2 of

        exp(-u A) C exp(u A) - exp(2u B) C exp(-2u B).

    Both terms start at C. Unitary conjugation preserves the operator norm,
    so their difference has norm at most u * (||[A,C]|| + 2 ||[B,C]||).
    Integrate first over u, then over one step s = 0..dt using variation of
    constants. The resulting dt**3/24 factor multiplies the norm sum. Errors
    add over unitary steps. The probability (1 - <Z>)/2 changes by at most
    the state-vector error since Z has norm one.
    """
    # Only field terms at an edge's ends can fail to commute with that edge.
    # Each commutator costs at most twice the product of the two norms.
    degree = [0] * len(fields)
    for i, j in edges:
        degree[i] += 1
        degree[j] += 1
    ac = 4 * abs(coupling) * math.fsum((abs(fields[i]) + abs(fields[j])) ** 2 for i, j in edges)
    # A second edge must meet the same site as the original field term.
    bc = 4 * coupling**2 * math.fsum(abs(h) * d**2 for h, d in zip(fields, degree))
    return min(1.0, time**3 * (ac + 2 * bc) / (24 * steps**2))


def quench(
    *,
    sites=5,
    graph="chain",
    coupling=1.0,
    field=0.85,
    time=2.0,
    steps=32,
    noise=0.0,
    seed=1701,
):
    """Compare a single X pulse on site 0 with leaving all spins up.

    Loss is the Born probability that site 1 reads 1 instead of the desired
    0 in a Z measurement. Positive gain means the pulse lowers that loss at
    the chosen final time. This is conditional on one fixed field realization.
    Each local field has a uniform offset in [-noise, noise] drawn once
    before forking. There is no sampling of measurement outcomes.

    The chain is open. The ring adds an edge between its ends, counting the
    edge only once for two sites. The off control removes every interaction.
    Frames include time zero just after the pulse and each coarse endpoint,
    using the refined solution with twice as many time steps.
    """
    integer(sites, "sites", 2, 8)
    integer(steps, "steps", 4, 96)
    integer(seed, "seed", 0, 2**31 - 1)
    if graph not in ("chain", "ring", "off"):
        raise ValueError("graph must be chain, ring or off")
    try:
        parameters = {
            "sites": sites,
            "graph": graph,
            "coupling": bounded(coupling, "coupling", -2, 2),
            "field": bounded(field, "field", 0, 2),
            "time": bounded(time, "time", 0, 5),
            "steps": steps,
            "noise": bounded(noise, "noise", 0, 0.5),
            "seed": seed,
        }
    except OverflowError as exc:
        raise ValueError("coupling, field, time or noise exceeds the model range") from exc
    edges = [] if graph == "off" else [[i, i + 1] for i in range(sites - 1)]
    if graph == "ring" and sites > 2:
        edges.append([0, sites - 1])
    tape = Tape(seed)
    fields = [field + noise * (2 * tape.uniform("field", i) - 1) for i in range(sites)]
    checkpoint = Checkpoint.freeze(
        {
            "initial": Register.zero(sites).dump(),
            "parameters": parameters,
            "fields": fields,
            "edges": edges,
        }
    )
    run = fork(checkpoint, {"leave": False, "flip": True}, _branch, draws=1, seed=seed, budget=2)
    branches = {name: rows[0] for name, rows in run["branches"].items()}
    leave, flip = branches["leave"], branches["flip"]
    gain = leave["loss"] - flip["loss"]
    coarse_gain = leave["coarse_loss"] - flip["coarse_loss"]
    convergence = {
        key: max(leave["diagnostics"][key], flip["diagnostics"][key])
        for key in leave["diagnostics"]
    }
    loss_bound = _split_bound(fields, edges, coupling, time, 2 * steps)
    gain_bound = 2 * loss_bound
    return {
        "label": "Conditional Ising quench on a classical CPU",
        "model": (
            "Start with all spins at 0. Flip applies X to site 0 once. Leave applies no pulse. "
            "Both evolve under H = -J sum_edges Z_i Z_j - sum_i h_i X_i with hbar = 1 "
            "and the same static fields. Loss is the probability that site 1 reads 1. "
            "Positive gain means the pulse increases the chance of reading 0 at the final time."
        ),
        "parameters": parameters,
        "edges": edges,
        "fields": fields,
        "checkpoint_id": checkpoint.id,
        "run_id": run["id"],
        "target": {"site": 1, "bit": 0},
        "branches": branches,
        "gain": gain,
        "convergence": {
            "steps": steps,
            "fine_steps": 2 * steps,
            "coarse_gain": coarse_gain,
            "gain_change": abs(gain - coarse_gain),
            "loss_split_bound": loss_bound,
            "gain_split_bound": gain_bound,
            "gain_interval": [max(-1.0, gain - gain_bound), min(1.0, gain + gain_bound)],
            "guidance": (
                "Step changes compare two grids. The separate analytical interval bounds "
                "the final gain for this model in ideal arithmetic, excluding roundoff. "
                "If it spans zero, refine the grid before inferring a direction. "
                "Agreement in sign between two grids alone can be misleading."
            ),
            **convergence,
        },
    }
