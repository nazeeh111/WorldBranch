"""Check the spin quench on a classical CPU with optional NumPy.

Run `python -m research.spin_check` from the checkout. Add `--sweep` to
exercise every supported network shape and size with static field disorder.
A dense eigensolve of the full Hamiltonian supplies the continuous-time reference.
Dense split propagators check the implementation and its error diagnostics
even when a large time step gives a poor approximation to that reference.
The checker shares the SDK's deterministic disorder draws but uses no
production state evolution or measurement routines.
"""

import argparse
import itertools
from math import log2
from random import Random

import numpy as np

from worldbranch.engine import Tape

X = np.array([[0.0, 1.0], [1.0, 0.0]])
Z = np.diag([1.0, -1.0])
ATOL = 2e-10  # Includes entropy near a zero eigenvalue of a reduced density matrix.


def _site(matrix, i, sites):
    """Tensor factors run from the most significant site to site zero."""
    return np.kron(np.eye(2 ** (sites - i - 1)), np.kron(matrix, np.eye(2**i)))


def _observables(states, hamiltonian, spins):
    """Rows are pure states. Trace out all but one site for its local observables."""
    count, sites = len(states), len(spins)
    np.testing.assert_allclose(np.linalg.norm(states, axis=1), 1, atol=1e-11, rtol=0)
    tensor = states.reshape((count,) + (2,) * sites)
    blocks = np.stack(
        [np.moveaxis(tensor, -1 - i, 1).reshape(count, 2, -1) for i in range(sites)], axis=1
    )
    rho = blocks @ blocks.conj().swapaxes(-1, -2)
    weights = np.clip(np.linalg.eigvalsh(rho), 0, 1)
    logs = np.log2(weights, where=weights > 0, out=np.zeros_like(weights))
    z = np.trace(rho @ Z, axis1=-2, axis2=-1).real
    zz = np.einsum("tb,ib,jb->tij", abs(states) ** 2, spins, spins)
    return {
        "z": z,
        "x": np.trace(rho @ X, axis1=-2, axis2=-1).real,
        "zz": zz,
        "connected": zz - z[:, :, None] * z[:, None, :],
        "entropy": -(weights * logs).sum(axis=-1),
        "energy": (states.conj() * (states @ hamiltonian.T)).sum(axis=1).real,
        "loss": rho[:, 1, 1, 1].real,
    }


def _split_states(spectrum, diagonal, duration, steps):
    """Propagate both initial columns using dense field and interaction matrices."""
    values, vectors = spectrum
    dt = duration / steps
    half = (vectors * np.exp(-0.5j * dt * values)) @ vectors.T
    step = half @ (np.exp(-1j * dt * diagonal)[:, None] * half)
    states = [np.eye(len(diagonal), 2)]  # |00...0> and |00...1>
    for _ in range(steps):
        states.append(step @ states[-1])
    return np.array(states)


def _max_error(actual, expected):
    return float(np.max(np.abs(actual - expected)))


def _close(actual, expected, label):
    np.testing.assert_equal(np.shape(actual), np.shape(expected), err_msg=label)
    np.testing.assert_allclose(actual, expected, rtol=0, atol=ATOL, equal_nan=False, err_msg=label)


def _diagnostics(coarse, fine, frames):
    norm_error = np.array([f["norm_error"] for f in frames])
    if not np.all((norm_error >= 0) & (norm_error < ATOL)):
        raise AssertionError(f"invalid reported norm errors: {norm_error}")
    return {
        **{
            f"max_{name}_change": _max_error(coarse[name], fine[name])
            for name in ("loss", "z", "entropy", "connected")
        },
        "max_energy_drift": _max_error(fine["energy"], fine["energy"][0]),
        "max_norm_error": norm_error.max(),
    }


def _commutators(a, diagonal, fields, edges, coupling):
    """Compare dense nested-commutator norms with a sum over Pauli terms."""
    # Overall powers of i leave the norms unchanged. These double commutators
    # of real symmetric matrices are symmetric, so absolute eigenvalues suffice.
    b = np.diag(diagonal)
    c = a @ b - b @ a
    norms = np.max(np.abs(np.linalg.eigvalsh([a @ c - c @ a, b @ c - c @ b])), axis=1)
    ac = bc = 0.0
    for edge in edges:
        for i in edge:
            # [X_i, Z_i Z_j] gives a Y_i Z_j term. A further X can act
            # at either end, whereas a further ZZ must touch the Y site.
            weight = 4 * abs(fields[i] * coupling)
            ac += weight * sum(abs(fields[k]) for k in edge)
            bc += weight * sum(abs(coupling) for other in edges if i in other)
    if norms[0] > ac + ATOL or norms[1] > bc + ATOL:
        raise AssertionError("Pauli sum underestimated a nested commutator")
    return norms[0] + 2 * norms[1], ac + 2 * bc


def check_case(
    quench, *, sites, graph, coupling, field, time, noise=0.0, seed=1701, levels=(16, 32, 64)
):
    """Compare the public quench output to two independent matrix calculations."""
    if not 2 <= sites <= 8:
        raise ValueError("the dense check supports two through eight sites")
    edges = [] if graph == "off" else [(i, i + 1) for i in range(sites - 1)]
    if graph == "ring" and sites > 2:
        edges.append((0, sites - 1))
    tape = Tape(seed)
    fields = [field + noise * (2 * tape.uniform("field", i) - 1) for i in range(sites)]
    spins = np.array([_site(Z, i, sites).diagonal() for i in range(sites)])
    transverse = -sum(h * _site(X, i, sites) for i, h in enumerate(fields))
    diagonal = np.zeros(2**sites)
    for i, j in edges:
        diagonal -= coupling * spins[i] * spins[j]
    hamiltonian = transverse + np.diag(diagonal)
    energies, vectors = np.linalg.eigh(hamiltonian)
    field_spectrum = np.linalg.eigh(transverse)
    dense, pauli = _commutators(transverse, diagonal, fields, edges, coupling)
    rows = []
    previous_steps = previous_states = None
    for steps in levels:
        run = quench(
            sites=sites,
            graph=graph,
            coupling=coupling,
            field=field,
            time=time,
            steps=steps,
            noise=noise,
            seed=seed,
        )
        label = f"{sites} sites, {graph}, {steps} steps"
        np.testing.assert_equal(run["edges"], [list(pair) for pair in edges], label)
        np.testing.assert_equal(run["target"], {"site": 1, "bit": 0}, label)
        _close(run["fields"], fields, f"{label} static fields")
        times = np.linspace(0, time, steps + 1)
        if previous_steps == steps:
            coarse = previous_states
        else:
            coarse = _split_states(field_spectrum, diagonal, time, steps)
        fine = _split_states(field_spectrum, diagonal, time, 2 * steps)
        previous_steps, previous_states = 2 * steps, fine
        errors, losses, metrics = {}, {}, {}
        split_error = 0.0
        for branch, basis in (("leave", 0), ("flip", 1)):
            # For real H, row 'basis' expands the starting state in its eigenbasis.
            states = (np.exp(-1j * np.outer(times, energies)) * vectors[basis]) @ vectors.T
            exact = _observables(states, hamiltonian, spins)
            if not edges:
                # Independent single-spin rotations in a transverse field.
                z = np.cos(2 * np.outer(times, fields))
                if basis:
                    z[:, 0] *= -1
                _close(exact["z"], z, f"{label} {branch} analytic rotations")
                _close(exact["loss"], np.sin(times * fields[1]) ** 2, f"{label} analytic loss")
            split = _observables(fine[::2, :, basis], hamiltonian, spins)
            low = _observables(coarse[:, :, basis], hamiltonian, spins)
            result = run["branches"][branch]
            frames = result["frames"]
            _close([f["time"] for f in frames], times, f"{label} {branch} times")
            for name, reference in exact.items():
                values = np.array([f[name] for f in frames])
                _close(values, split[name], f"{label} {branch} {name}")
                split_error = max(split_error, _max_error(values, split[name]))
                errors[name] = max(errors.get(name, 0), _max_error(values, reference))
            losses[branch] = np.array([model["loss"][-1] for model in (exact, low, split)])
            _close(result["loss"], split["loss"][-1], f"{label} {branch} final loss")
            _close(result["coarse_loss"], low["loss"][-1], f"{label} {branch} coarse loss")
            for key, expected in _diagnostics(low, split, frames).items():
                _close(result["diagnostics"][key], expected, f"{label} {branch} {key}")
                metrics[key] = max(metrics.get(key, 0), expected)
        gain, coarse_gain, split_gain = losses["leave"] - losses["flip"]
        _close(run["gain"], split_gain, f"{label} signed gain")
        metrics["coarse_gain"] = coarse_gain
        metrics["gain_change"] = abs(split_gain - coarse_gain)
        errors["gain"] = float(abs(run["gain"] - gain))
        factor = time**3 / (24 * (2 * steps) ** 2)
        if max(errors["loss"], errors["gain"] / 2) > factor * dense + ATOL:
            raise AssertionError(f"{label} exceeded the dense commutator bound")
        bound = min(1.0, factor * pauli)
        metrics["loss_split_bound"] = bound
        metrics["gain_split_bound"] = 2 * bound
        metrics["gain_interval"] = [max(-1, split_gain - 2 * bound), min(1, split_gain + 2 * bound)]
        for name, expected in {**metrics, "steps": steps, "fine_steps": 2 * steps}.items():
            _close(run["convergence"][name], expected, f"{label} {name}")
        lower, upper = run["convergence"]["gain_interval"]
        if not lower - ATOL <= gain <= upper + ATOL:
            raise AssertionError(f"{label} full-Hamiltonian gain outside reported interval")
        rows.append(
            {
                "steps": steps,
                "split_error": split_error,
                "errors": errors,
                "gain": run["gain"],
                "coarse_gain": run["convergence"]["coarse_gain"],
                "interval": (lower, upper),
                "reference_gain": float(gain),
            }
        )
    return rows


def _orders(rows):
    """Measure the order separately for each observable on successive grids."""
    orders = []
    for name in rows[0]["errors"]:
        errors = [row["errors"][name] for row in rows]
        # Some observables remain unchanged by symmetry, e.g. two-site gain.
        if max(errors) <= ATOL:
            continue
        for a, b in itertools.pairwise(errors):
            if not (a > 0 and b > 0 and 1.8 < log2(a / b) < 2.2):
                raise AssertionError(f"expected second-order convergence for {name}: {errors}")
            orders.append(log2(a / b))
    return orders


def _sweep(quench):
    """Cover all graph and size choices, including mixed-sign local fields."""
    rng = Random(239)
    for sites, graph in itertools.product(range(2, 9), ("chain", "ring", "off")):
        yield from check_case(
            quench,
            sites=sites,
            graph=graph,
            coupling=rng.uniform(-2, 2),
            field=rng.uniform(0, 0.35),
            noise=0.5,
            seed=2**31 - 1,
            time=rng.uniform(0.4, 5),
            levels=(4, 24),
        )


def main():
    from worldbranch.spins import quench

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sweep", action="store_true", help="check every graph at 2–8 sites")
    args = parser.parse_args()
    cases = [
        {"sites": 5, "graph": "chain", "coupling": 1, "field": 0.85, "time": 2},
        {
            "sites": 4,
            "graph": "ring",
            "coupling": -0.75,
            "field": 1.17,
            "time": 1.45,
            "noise": 0.21,
            "seed": 83,
        },
        {"sites": 2, "graph": "ring", "coupling": 1.2, "field": 0.55, "time": 0.9, "noise": 0.31},
        {
            "sites": 8,
            "graph": "chain",
            "coupling": 0.71,
            "field": 0.88,
            "time": 0.67,
            "noise": 0.17,
        },
    ]
    controls = [
        {"sites": 3, "graph": "off", "coupling": 1.5, "field": 0.98, "time": 2.3, "noise": 0.41},
        {"sites": 4, "graph": "chain", "coupling": 1, "field": 0, "time": 3},
        {"sites": 3, "graph": "ring", "coupling": 2, "field": 2, "time": 0},
    ]
    print("Maximum absolute errors against the full Hamiltonian over both branches and all frames.")
    print("Each displayed trajectory uses twice the requested step count.")
    print("Order 2 means that halving the time step reduces the error by a factor of four.")
    for case in cases:
        rows = check_case(quench, **case)
        orders = _orders(rows)
        gain = rows[0]["reference_gain"]
        gain_text = f"{gain:.9g}" if abs(gain) > ATOL else "zero within tolerance"
        print(
            f"{case['sites']} sites, {case['graph']}, split check "
            f"{max(r['split_error'] for r in rows):.3g}, "
            f"full Hamiltonian gain {gain_text}"
        )
        for row in rows:
            details = " ".join(f"{k}={v:.3g}" for k, v in row["errors"].items())
            lo, hi = row["interval"]
            print(f"  {row['steps']:2} steps  {details}  gain interval [{lo:.5g}, {hi:.5g}]")
        print(f"  measured orders above roundoff {min(orders):.3f} to {max(orders):.3f}")
    for case in controls:
        (row,) = check_case(quench, **case, levels=(4,))
        _close(max(row["errors"].values()), 0, f"commuting control {case}")
    print("Disconnected, zero-field and zero-time controls agree within", ATOL)

    # Agreement on the sign between two coarse grids can be misleading.
    stress, refined = check_case(
        quench, sites=3, graph="ring", coupling=2, field=2, time=5, levels=(32, 96)
    )
    print(
        "Strong-field three-site ring, signed gains at 32 steps "
        f"(coarse {stress['coarse_gain']:+.6f}, displayed {stress['gain']:+.6f}), "
        f"96 steps {refined['gain']:+.6f}, full Hamiltonian {stress['reference_gain']:+.6f}. "
        f"The 32-step interval {list(stress['interval'])} admits either sign."
    )
    if args.sweep:
        extra = list(_sweep(quench))
        worst = max(r["split_error"] for r in extra)
        print(f"{len(extra)} additional grids passed. Largest split discrepancy {worst:.3g}.")
    print("All reference gains fall within the reported splitting intervals up to roundoff.")


if __name__ == "__main__":
    main()
