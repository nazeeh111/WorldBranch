"""Value a hypothetical audit of one route before making a capacity decision."""

from __future__ import annotations

from fractions import Fraction
from itertools import pairwise
from math import comb, lcm
from typing import NamedTuple

from .decision import challenge
from .engine import integer
from .world import Panel, World, bounded

_DEFAULT_WORLD = World()


def _scale(*values):
    """Use the decimal inputs, with a common integer denominator."""
    numbers = [Fraction(str(x)) for x in values]
    unit = lcm(*(x.denominator for x in numbers))
    return unit, [x.numerator * (unit // x.denominator) for x in numbers]


def _metrics(net, count, cost_cents):
    cost = count * Fraction(cost_cents, 100)
    return {
        "expected_records": float(count),
        "expected_cost": float(cost),
        "gross_value": float(net + cost),
        "net_value": float(net),
    }


def _fixed(net, n, cost_cents):
    return {"records": n, **_metrics(net, n, cost_cents)}


def _rules(actions):
    """Inclusive intervals of hits among the records seen so far."""
    intervals = []
    for hits, action in enumerate(actions):
        if intervals and intervals[-1]["action"] == action:
            intervals[-1]["through"] = hits
        else:
            intervals.append({"from": hits, "through": hits, "action": action})
    return intervals


class _Plan(NamedTuple):
    net: Fraction
    count: Fraction
    fixed_net: Fraction
    size: int
    cap_net: Fraction
    policy: list


def _optimize(g1, g2, p1, p2, cap, cost_cents, weight):
    """Backward induction on (records, hits). All comparisons are exact.

    A cell's masses are for *one ordering* of its observations. A continuation
    adds its two children, each with its own mass. Only the fixed-size sums
    need the binomial multiplicity. Scale every depth to the same denominator
    so a decision never requires division by a small or zero probability.
    """
    rates, (p, q) = _scale(p1, p2)
    dollars, (a, b, price) = _scale(g1, g2, Fraction(cost_cents, 100))
    prior, (w,) = _scale(weight)
    mass = prior * rates**cap
    unit = dollars * mass
    baseline = max(0, w * a + (prior - w) * b) * rates**cap
    # The likelihood ratio is monotone in hits. If even all hits versus
    # all misses cannot change the better action, information is worth zero.
    hits = w * a * p**cap + (prior - w) * b * q**cap
    misses = w * a * (rates - p) ** cap + (prior - w) * b * (rates - q) ** cap
    if min(hits, misses) >= 0 or max(hits, misses) <= 0:
        zero = Fraction(0)
        return _Plan(zero, zero, zero, 0, -cap * Fraction(cost_cents, 100), [])

    totals, gains = [], []
    for x in range(cap + 1):
        left = w * p**x * (rates - p) ** (cap - x)
        right = (prior - w) * q**x * (rates - q) ** (cap - x)
        totals.append(left + right)
        gains.append(left * a + right * b)
    fixed = [0] * (cap + 1)
    policy = []
    next_value, next_count = [], []
    for n in range(cap, -1, -1):
        value, count, actions = [], [], []
        fixed_gain = 0
        for x, (here, gain) in enumerate(zip(totals, gains)):
            reward = max(0, gain)
            fixed_gain += comb(n, x) * reward
            action = "reserve" if gain > 0 else "wait"
            visits = 0
            if not here:
                action = "impossible"
            elif n < cap:
                more = next_value[x] + next_value[x + 1] - price * here
                if more > reward:
                    action = "sample"
                    reward = more
                    visits = here + next_count[x] + next_count[x + 1]
            actions.append(action)
            value.append(reward)
            count.append(visits)
        policy.append({"records": n, "rule": _rules(actions)})
        fixed[n] = fixed_gain - baseline - price * n * mass
        next_value, next_count = value, count
        totals = [u + v for u, v in pairwise(totals)]
        gains = [u + v for u, v in pairwise(gains)]

    net = Fraction(next_value[0] - baseline, unit)
    records = Fraction(next_count[0], mass)
    size = max(range(cap + 1), key=fixed.__getitem__)
    return _Plan(
        net, records, Fraction(fixed[size], unit), size, Fraction(fixed[cap], unit), policy[::-1]
    )


def _routes(panel, state, selected, other, records):
    def incident(world):
        return {(e["work"], e["home"]): e for e in panel.effects(state, world)}

    left, right = incident(selected), incident(other)
    for pair in sorted(left.keys() | right.keys()):
        a, b = left.get(pair, {}), right.get(pair, {})
        excess = a.get("excess", b.get("excess"))
        p, q = a.get("rate", 0), b.get("rate", 0)
        if excess <= 0 or p == q:
            continue
        # Use the same published rates as challenge(). A route present in
        # just one network has rate zero in the other.
        yield {
            "route": list(pair),
            "selected_rate": round(p, 9),
            "other_rate": round(q, 9),
            "excess": excess,
            "gap": round(abs(a.get("impact", 0) - b.get("impact", 0)), 9),
            "cap": min(records, int(excess)),
        }


def design(
    panel: Panel,
    state: str,
    *,
    records=100,
    cost_cents=5,
    weight=0.5,
    world: World = _DEFAULT_WORLD,
):
    """Rank all differing incident routes against the challenge's comparison.

    Choose a single route before observing any hits. The modeled excess at
    its workplace caps the number of independent draws. Benefits are dollars
    relative to choosing optimally without sampling. Prefer stopping to
    paying for a draw on a tie, and waiting to reserving on a tie.

    Compare the challenge's nine-decimal gains and rates exactly. The JSON
    reports expectations as floats. Policy intervals count hits inclusively
    after the indicated number of records, starting with zero.
    """
    integer(records, "records", 0, 100)
    integer(cost_cents, "cost_cents", 0, 10**6)
    weight = bounded(weight, "prior", 0, 1)
    comparison = challenge(panel, state, world)
    alternative = comparison["compare"]
    rows = comparison["worlds"]
    g1, g2 = rows["selected"]["gain"], rows[alternative]["gain"]
    other = World.read(rows[alternative]["world"])
    w = Fraction(str(weight))
    left, right = w * Fraction(str(g1)), (1 - w) * Fraction(str(g2))
    without = "reserve" if left + right > 0 else "wait"
    perfect = max(0, left) + max(0, right) - max(0, left + right)
    ranking = []
    best_fixed = {"route": None, **_fixed(0, 0, cost_cents)}
    fixed_net = 0
    policy, best_key = [], None
    for row in _routes(panel, state, world, other, records):
        plan = _optimize(
            g1, g2, row["selected_rate"], row["other_rate"], row["cap"], cost_cents, weight
        )
        row.update(_metrics(plan.net, plan.count, cost_cents))
        row["at_cap"] = _fixed(plan.cap_net, row["cap"], cost_cents)
        row["fixed"] = _fixed(plan.fixed_net, plan.size, cost_cents)
        # Prefer fewer records, then larger contrasts, then alphabetical routes.
        key = (-plan.net, plan.count, -row["gap"], row["route"])
        ranking.append((key, row))
        if plan.net > 0 and (best_key is None or key < best_key):
            best_key, policy = key, plan.policy
        if (plan.fixed_net, -plan.size) > (fixed_net, -best_fixed["records"]):
            fixed_net = plan.fixed_net
            best_fixed = {"route": row["route"], **row["fixed"]}

    routes = [row for _, row in sorted(ranking)]
    return {
        "schema": "worldbranch.audit/1",
        "released_at": panel.origin.current.source["released_at"],
        "world": world.encode(),
        "state": state,
        "forecast_id": comparison["forecast_id"],
        "alternative": alternative,
        "selected_gain": g1,
        "other_gain": g2,
        "prior_selected": weight,
        "records": records,
        "cost_cents": cost_cents,
        "without_sample": without,
        "prior_gain": float(left + right),
        "no_sample": {"action": without, **_fixed(0, 0, cost_cents)},
        "best_possible": float(perfect),
        "recommendation": "sample" if best_key else "no_sample",
        "best": routes[0] if best_key else None,
        "best_fixed": best_fixed,
        "routes": routes,
        "policy": policy,
        "assumptions": [
            "One route is chosen before observing any records.",
            "A hit is a linked excess record from the workplace to the specified home.",
            "Given the network, hits are independent with the displayed route probability.",
            "Given the network, observations leave expected contract savings unchanged.",
            "Contract gains compare reserving with waiting, in dollars.",
            "Information values compare with acting optimally without a sample, in dollars.",
        ],
    }
