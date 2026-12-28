"""A sharp decision interval when only two binary marginal rates are known.

Risks are conditional probabilities of a one-unit loss in the order 00, 01,
10, 11. An intervention also incurs a fixed fee. A single joint probability
indexes all distributions with the two marginals. No fitted causal model is
implied by a risk table.
"""

from __future__ import annotations

from math import fsum, sqrt
from statistics import fmean, stdev

from .engine import Checkpoint, fork, integer
from .probe import value
from .world import bounded

TOL = 1e-12
POLICIES = ("leave", "protect")


def _probabilities(values):
    if not isinstance(values, (list, tuple)) or len(values) != 4:
        raise ValueError("provide four risks in 00, 01, 10, 11 order")
    return [bounded(v, "conditional risk", 0, 1) for v in values]


def _policy(g):
    return "protect" if g > TOL else "leave"


def _draw(state, action, tape):
    a, b = state["rates"]
    q = action["joint"]
    x = tape.uniform("first") < a
    # The selected denominator is strictly positive, even at deterministic margins.
    y = tape.uniform("second") < (q / a if x else (b - q) / (1 - a))
    policy = action["policy"]
    cut = state["risk"][policy][2 * x + y]
    u = tape.uniform("outcome")
    failed = u < cut
    return {
        "events": f"{int(x)}{int(y)}",
        "uniform": u,
        "failure": failed,
        "loss": float(failed) + (state["fee"] if policy == "protect" else 0),
    }


def depend(
    leave,
    protect,
    *,
    first,
    second,
    joint,
    fee,
    draws=128,
    seed=1701,
    budget=4096,
    samples=20,
    prior=0.5,
):
    """Compare independence to a user-specified joint rate, preserving both marginals.

    Exact means integrate over all four patterns. The simulation uses common
    uniforms for both actions and both worlds. The optional external sample
    observes failures under the unchanged policy, independent of the future
    decision conditional on the world. The prior weights independence.
    """
    a = bounded(first, "first rate", 0, 1)
    b = bounded(second, "second rate", 0, 1)
    fee = bounded(fee, "fee", 0, 1)
    prior = bounded(prior, "prior", 0, 1)
    integer(samples, "sample size", 0, 10000)
    integer(draws, "draws", 2, 4096)
    low, high = max(0.0, fsum([a, b, -1.0])), min(a, b)
    q = bounded(joint, "joint rate", 0, 1)
    if q < low - TOL or q > high + TOL:
        raise ValueError(f"joint rate must be between {low:.8g} and {high:.8g}")
    q = min(high, max(low, q))
    risks = {"leave": _probabilities(leave), "protect": _probabilities(protect)}
    cp = Checkpoint.freeze({"rates": [a, b], "risk": risks, "fee": fee})

    def exact(j):
        weights = [max(0.0, w) for w in (fsum([1, -a, -b, j]), b - j, a - j, j)]
        if abs(fsum(weights) - 1) > TOL:
            raise ArithmeticError("invalid joint table")
        risk = {
            key: min(1.0, fsum(p * r for p, r in zip(weights, row, strict=True)))
            for key, row in risks.items()
        }
        gain = fsum([risk["leave"], -risk["protect"], -fee])
        return {
            "joint": j,
            "weights": weights,
            "risk": risk,
            "loss": {"leave": risk["leave"], "protect": risk["protect"] + fee},
            "gain": gain,
            "action": _policy(gain),
        }

    endpoints = [exact(low), exact(high)]
    lower, upper = sorted(r["gain"] for r in endpoints)
    # d/dq of E[loss(leave)-loss(protect)]. Marginals and fixed fee cancel.
    slope = fsum(
        sign * (x - y) for sign, x, y in zip((1, -1, -1, 1), risks["leave"], risks["protect"])
    )
    switch = None
    if abs(slope) > TOL:
        root = low - endpoints[0]["gain"] / slope
        if low - TOL <= root <= high + TOL:
            switch = min(high, max(low, root))

    worlds = {"independent": exact(a * b), "alternative": exact(q)}
    actions = {
        name + "_" + policy: {"joint": record["joint"], "policy": policy}
        for name, record in worlds.items()
        for policy in POLICIES
    }
    trial = fork(cp, actions, _draw, seed=seed, draws=draws, budget=budget)
    for name, record in worlds.items():
        x, y = (trial["branches"][name + "_" + policy] for policy in POLICIES)
        pairs = list(zip(x, y, strict=True))
        if any((l["events"], l["uniform"]) != (r["events"], r["uniform"]) for l, r in pairs):
            raise ArithmeticError("unmatched shocks")
        delta = [l["loss"] - r["loss"] for l, r in pairs]
        record["simulated_gain"] = fmean(delta)
        record["paired_se"] = stdev(delta) / sqrt(draws)

    first_world, other = worlds.values()
    probe = value(
        first_world["gain"],
        other["gain"],
        first_world["risk"]["leave"],
        other["risk"]["leave"],
        samples,
        prior,
    )

    # The sample-value routine uses staffing labels. Expose only policy-neutral labels here.
    def translate(x):
        return {"wait": "leave", "reserve": "protect", "impossible": "impossible"}[x]

    probe["without_sample"] = translate(probe["without_sample"])
    for rule in probe["rule"]:
        rule["action"] = translate(rule["action"])
    probe["distinct"] = abs(first_world["risk"]["leave"] - other["risk"]["leave"]) > TOL
    regrets = {"leave": max(0.0, upper), "protect": max(0.0, -lower)}
    return {
        "label": "Conditional scenarios with fixed marginal rates",
        "checkpoint": cp.thaw(),
        "worlds": worlds,
        "reversal": first_world["action"] != other["action"],
        "feasible": [low, high],
        "endpoints": endpoints,
        "gain_range": [lower, upper],
        "slope": slope,
        "switch": switch,
        "invariant": endpoints[0]["action"] == endpoints[1]["action"],
        "max_regret": regrets,
        "minimax": _policy(regrets["leave"] - regrets["protect"]),
        "probe": probe,
        "trace": trial,
    }
