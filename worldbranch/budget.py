"""Bounded integration over three network scenarios, returning state-level decisions and error bounds."""

from __future__ import annotations

from math import fsum

from .engine import integer
from .geo import STATES
from .world import World


def network_shifts(panel):
    return list(
        zip(panel.move(), panel.move(World(graph="acs15")), panel.move(World(strength=0.5)))
    )


def integrate(panel, budget=738, *, shifts=None):
    """Eliminate saturated cells. Evaluate crossing cells in worst-case loss order.

    A cell is an office, shock and graph. Three gains cost three evaluations. The gain bounds use no network totals except
    one lower and upper shift over the three complete, common network evaluations.
    """
    n = len(panel.local[0])
    integer(budget, "evaluation budget", 0, 10**7)
    if shifts is None:
        shifts = network_shifts(panel)
    offices = []
    for i, state in enumerate(STATES):
        contract = panel.contract(state)
        lo, hi = min(shifts[i]), max(shifts[i])
        floor = -contract.block * contract.price_cents / 100
        cap = contract.block * (contract.rush_cents - contract.price_cents) / 100
        total = 0.0
        work = []
        for shock, x in enumerate(panel.local[i]):
            if x + hi <= contract.capacity:
                total += 3 * floor
            elif x + lo >= contract.capacity + contract.block:
                total += 3 * cap
            else:
                work.append(shock)
        # Without inspecting any interior cost, uncomputed gains lie in [floor,cap].
        lower = (total + len(work) * 3 * floor) / (3 * n)
        upper = (total + len(work) * 3 * cap) / (3 * n)
        offices.append(
            {
                "state": state,
                "contract": contract,
                "lo": lower,
                "hi": upper,
                "total": total,
                "todo": work,
                "computed": 0,
                "evaluated": [],
                "n": 3 * n,
            }
        )
    cells = sum(len(o["todo"]) * 3 for o in offices)
    spent = 0
    while True:
        candidates = [
            (min(-o["lo"], o["hi"]), i)
            for i, o in enumerate(offices)
            if o["todo"] and o["lo"] <= 1e-9 < o["hi"]
        ]
        if not candidates or spent + 3 > budget:
            break
        _, i = max(candidates)
        o = offices[i]
        k = o["todo"].pop()
        c = o["contract"]
        o["total"] += fsum(c.gain(panel.local[i][k] + d) for d in shifts[i])
        o["computed"] += 3
        o["evaluated"].append(k)
        spent += 3
        o["lo"] = (o["total"] - 3 * len(o["todo"]) * c.block * c.price_cents / 100) / o["n"]
        o["hi"] = (
            o["total"] + 3 * len(o["todo"]) * c.block * (c.rush_cents - c.price_cents) / 100
        ) / o["n"]
    for o in offices:
        lo, hi = o["lo"], o["hi"]
        o["act"] = int(lo + hi > 2e-9)
        o["bound"] = max(0, min(-lo, hi))
        o["certified"] = lo > 1e-9 or hi <= 1e-9
        o["action"] = "reserve" if o["act"] else "wait"
        o["remaining"] = 3 * len(o.pop("todo"))
        o.pop("contract")
    return {
        "budget": budget,
        "spent": spent,
        "candidates": cells,
        "saturation_tests": n * len(STATES),
        "offices": offices,
    }
