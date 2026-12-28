"""Measurement design for two conditional network hypotheses. No individual data."""

from __future__ import annotations

from math import exp, fsum, lgamma, log, log1p

from .engine import integer
from .world import bounded


def _binomial(n, p):
    if p == 0:
        return [1.0] + [0.0] * n
    if p == 1:
        return [0.0] * n + [1.0]
    logfac = lgamma(n + 1)
    logp, logq = log(p), log1p(-p)
    mass = [
        exp(logfac - lgamma(x + 1) - lgamma(n - x + 1) + x * logp + (n - x) * logq)
        for x in range(n + 1)
    ]
    z = fsum(mass)
    return [m / z for m in mass]


def value(g1, g2, p1, p2, n, weight=0.5):
    """Gross value if the sample only updates the network probabilities.

    Conditional on the network, observing the signal must leave expected
    contract saving unchanged. Independent binomial draws alone do not ensure this.
    """
    integer(n, "records", 0, 10000)
    for label, p in (("prior", weight), ("rate 1", p1), ("rate 2", p2)):
        bounded(p, label, 0, 1)
    left, right = _binomial(n, p1), _binomial(n, p2)
    expected = []
    for i, (a, b) in enumerate(zip(left, right)):
        weighted = weight * a * g1 + (1 - weight) * b * g2
        expected.append(max(0.0, weighted))
    prior = weight * g1 + (1 - weight) * g2
    perfect = weight * max(0.0, g1) + (1 - weight) * max(0.0, g2) - max(0.0, prior)

    # Construct the signal rule in log-odds space, so extremely rare observations
    # do not vanish at the edge of the numerical probability representation.
    def logmass(x, p):
        if p in (0, 1):
            return 0 if x == n * p else float("-inf")
        return x * log(p) + (n - x) * log1p(-p)

    def signed(x):
        a = logmass(x, p1) + (log(weight) if weight else float("-inf"))
        b = logmass(x, p2) + (log1p(-weight) if weight < 1 else float("-inf"))
        m = max(a, b)
        if m == float("-inf"):
            return None
        return exp(a - m) * g1 + exp(b - m) * g2 > 0

    decisions = [signed(x) for x in range(n + 1)]
    rules = []
    for i, choice in enumerate(decisions):
        action = "impossible" if choice is None else ("reserve" if choice else "wait")
        if rules and rules[-1]["action"] == action:
            rules[-1]["through"] = i
        else:
            rules.append({"from": i, "through": i, "action": action})
    return {
        "records": n,
        "prior_selected": weight,
        "without_sample": "reserve" if prior > 0 else "wait",
        "best_possible": max(0.0, perfect),
        "gross_value": max(0.0, min(perfect, fsum(expected) - max(0.0, prior))),
        "rule": rules,
    }


def design(challenge, records=100, weight=0.5):
    """Use the largest contrast on an incident corridor, limited by the modeled excess."""
    integer(records, "records", 1, 10000)
    measurement = challenge["observation"]
    if not measurement or measurement["excess"] < 1:
        return None
    row = challenge["worlds"]
    n = min(records, int(measurement["excess"]))
    return {
        "label": "Hypothetical linked excess sample · independent draws assumed",
        "route": [measurement["work"], measurement["home"]],
        "alternative": challenge["compare"],
        **value(
            row["selected"]["gain"],
            row[challenge["compare"]]["gain"],
            measurement["selected_rate"],
            measurement["other_rate"],
            n,
            weight,
        ),
    }


def envelope(effects, local, contract):
    """Attainable extremes for independent retention of each active corridor in [0,1]."""
    lower = fsum(min(0, e["impact"]) for e in effects)
    upper = fsum(max(0, e["impact"]) for e in effects)
    worst = contract.forecast([max(0.0, x + lower) for x in local])
    best = contract.forecast([x + upper for x in local])
    return {
        "min_shift": lower,
        "max_shift": upper,
        "min_gain": worst["gain"],
        "max_gain": best["gain"],
        "invariant": best["action"] == worst["action"],
    }
