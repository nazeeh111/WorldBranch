"""Conditional mutual aid. Hold predicted workloads fixed while changing service eligibility.

Offices can spend idle *regular* slots on another office's overflow. Both have
a strict incentive at the clearing price. This is a hypothetical contract,
not a description of legal eligibility or observed agency behavior.
"""

from __future__ import annotations

from functools import lru_cache
from math import fsum
from statistics import fmean

from .engine import digest, integer
from .geo import STATES
from .world import Panel, position, routing

N = len(STATES)


@lru_cache(maxsize=32)
def routes(graph, seed):
    """Deterministic priority by the sender's workplace share, then the two postal codes."""
    g = routing(graph, seed)
    return tuple(
        sorted(
            ((i, j, r) for i, row in enumerate(g) for j, r in enumerate(row) if i != j and r),
            key=lambda row: (-row[2], STATES[row[0]], STATES[row[1]]),
        )
    )


def demand(panel):
    """Joint empirical revision shocks with the original full ACS assignment, unmodified."""
    shifts = panel.move()
    return tuple(zip(*(panel.sample(s, shifts=shifts) for s in STATES)))


def clear(contracts, loads, order, *, reserve=None, price=1002, service=802):
    """Settle at a fixed transfer price. Only the focal office may reserve a block."""
    if len(contracts) != N or len(loads) != N or any(x < 0 for x in loads):
        raise ValueError("expected nonnegative workloads for the 51 offices")
    integer(service, "service cost", 0, 10**6)
    integer(price, "transfer price", service + 1, min(c.rush_cents for c in contracts) - 1)
    owner = position(reserve) if reserve is not None else -1
    blocks = [c.block if i == owner else 0 for i, c in enumerate(contracts)]
    spare = [max(0.0, c.capacity - x) for c, x in zip(contracts, loads)]
    unmet = [max(0.0, x - c.capacity - b) for c, x, b in zip(contracts, loads, blocks)]
    received = [0.0] * N
    sent = [0.0] * N
    trades = []
    for i, j, p in order:
        if spare[i] and unmet[j]:
            quantity = min(spare[i], unmet[j], contracts[i].capacity * p)
            spare[i] -= quantity
            unmet[j] -= quantity
            received[j] += quantity
            sent[i] += quantity
            trades.append((i, j, quantity))
    # The transfer is internal. The seller earns price minus their handling cost.
    charges = [
        (b * c.price_cents + u * c.rush_cents + v * price - w * (price - service)) / 100
        for b, c, u, v, w in zip(blocks, contracts, unmet, received, sent)
    ]
    total = (
        fsum(
            b * c.price_cents + u * c.rush_cents + w * service
            for b, c, u, w in zip(blocks, contracts, unmet, sent)
        )
        / 100
    )
    if abs(fsum(sent) - fsum(received)) > 1e-7 or abs(fsum(charges) - total) > 1e-6:
        raise ArithmeticError("unbalanced exchange")
    for i, c in enumerate(contracts):
        if sent[i] + min(loads[i], c.capacity) > c.capacity + 1e-7:
            raise ArithmeticError("overcommitted regular capacity")
        if abs(unmet[i] + received[i] - max(0.0, loads[i] - c.capacity - blocks[i])) > 1e-7:
            raise ArithmeticError("missing overflow")
    return {
        "received": received,
        "sent": sent,
        "rush": unmet,
        "trades": trades,
        "costs": charges,
        "total": total,
    }


def margins(contracts, loads, order, price=1002):
    """One clearing suffices for every unilateral *private* comparison.

    Under fixed edge priority a focal buyer receives its old trades until
    the reduced need is met. Later trades may go to other offices. The focal
    purchase never creates transferable regular capacity.
    """
    receipt = clear(contracts, loads, order, price=price)
    return tuple(
        c.gain(x)
        - (c.rush_cents - price) / 100 * max(0.0, received - max(0, x - c.capacity - c.block))
        for c, x, received in zip(contracts, loads, receipt["received"])
    )


def simulate(panel: Panel, state, *, graph="acs20", price=1002, seed=1701):
    """Reclear both actions, tracking the focal buyer, spillovers and system cost."""
    idx = position(state)
    contracts = [panel.contract(s) for s in STATES]
    loads = demand(panel)
    edge_order = routes(graph, seed)
    pairs = []
    for (a, _), y in zip(panel.origin.pairs, loads):
        before = clear(contracts, y, edge_order, price=price)
        after = clear(contracts, y, edge_order, price=price, reserve=state)

        def selected(r):
            return {
                "private": r["costs"][idx],
                "system": r["total"],
                "received": r["received"][idx],
                "sent": r["sent"][idx],
                "rush": r["rush"][idx],
                "trades": [
                    [STATES[i], STATES[j], n] for i, j, n in r["trades"] if i == idx or j == idx
                ],
            }

        gain = before["costs"][idx] - after["costs"][idx]
        social = before["total"] - after["total"]
        if abs(gain - margins(contracts, y, edge_order, price)[idx]) > 1e-6:
            raise ArithmeticError("unilateral shortcut mismatch")
        pairs.append(
            {
                "week": a.week.isoformat(),
                "workload": y[idx],
                "wait": selected(before),
                "reserve": selected(after),
                "private_gain": gain,
                "system_gain": social,
                "others_gain": social - gain,
            }
        )
    g = fmean(r["private_gain"] for r in pairs)
    standalone = fmean(contracts[idx].gain(y[idx]) for y in loads)
    return {
        "label": "Hypothetical service exchange · all other offices wait",
        "panel": panel.id,
        "state": state,
        "graph": graph,
        "seed": seed,
        "price_cents": price,
        "handling_cost_cents": 802,
        "workload_id": digest(loads),
        "individual_effect": g,
        "others_gain": fmean(r["others_gain"] for r in pairs),
        "system_gain": fmean(r["system_gain"] for r in pairs),
        "without_exchange": standalone,
        "action": "reserve" if g > 1e-9 else "wait",
        "changed": (g > 1e-9) != (standalone > 1e-9),
        "paired": pairs,
    }
