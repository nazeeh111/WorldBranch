"""One exact, marginal-preserving exchange on the ACS commuting table."""

from __future__ import annotations

from functools import lru_cache
from math import floor, fsum

from .geo import STATES
from .world import N, World, flows, position


@lru_cache(maxsize=1)
def _pairs():
    """One alternative column suffices per row pair and destination.

    The target home must be excluded. Keep the two largest other-column minima
    before observing the target, since at most one of them can be excluded.
    """
    raw = flows()[2]
    rows = []
    for u in range(N):
        for v in range(u):
            choices = sorted(
                (
                    (min(raw[u][k], raw[v][k]), k)
                    for k in range(N)
                    if k != u and k != v and raw[u][k] and raw[v][k]
                ),
                reverse=True,
            )
            if len(choices) > 1:
                rows.append((u, v, choices[:2]))
    return tuple(rows)


@lru_cache(maxsize=N)
def _candidates(i):
    raw = flows()[2]
    rows = []
    for u, v, choices in _pairs():
        if i in (u, v) or min(raw[u][i], raw[v][i]) == 0:
            continue
        limit, k = choices[0] if i != choices[0][1] else choices[1]
        bound = min(limit, raw[u][i], raw[v][i])
        if bound >= 2:
            rows.append((u, v, k, bound))
    return tuple(rows)


def exchange(panel, state, world=World(), *, net=None):
    """Find the smallest worst relative edit among single four-cell exchanges.

    Preserve the row totals, column totals, diagonal and support. An increase to
    one cell is subtracted from a second in the same row, reversed in another row.
    The smallest *absolute* integer change within a row pair is determined by
    the expected-gain switch. If even 100% (exclusive) cannot switch, return None.
    """
    if world.worker_changes or (world.graph, world.strength, world.edges) != ("acs20", 1.0, ()):
        raise ValueError("exchange requires unedited 2016–20 routing at full strength")
    i = position(state)
    raw = flows()[2]
    c = panel.contract(state, world)
    y = panel.local[i]
    current = panel.move(world)[i] if net is None else net
    gains = lambda d: fsum(c.gain(x + d) for x in y) / len(y)
    original = gains(current)
    direction = 1 if original <= 1e-9 else -1
    distance = max(0.0, direction * (c.switch(y) - current))
    rates = [e / sum(row) for e, row in zip(panel.excess, raw)]
    chosen = None
    best = 1.0

    def reverses(d):
        return (gains(d) > 1e-9) != (original > 1e-9)

    for u, v, k, bound in _candidates(i):
        delta = rates[u] - rates[v]
        if not delta:
            continue
        if direction * delta < 0:
            u, v = v, u
            delta = -delta
        if distance > abs(delta) * bound * best + 1e-7:
            continue
        workers = max(1, floor(distance / abs(delta)))
        if workers >= bound or workers / bound >= best:
            continue
        while workers < bound and not reverses(current + delta * workers):
            workers += 1
        if workers >= bound or workers / bound >= best:
            continue
        while workers > 1 and reverses(current + delta * (workers - 1)):
            workers -= 1
        best = workers / bound
        chosen = (u, v, k, workers, delta)
    if not chosen:
        return None
    u, v, k, m, delta = chosen
    operations = [(u, i, m), (u, k, -m), (v, i, -m), (v, k, m)]
    cells = [
        {"work": STATES[a], "home": STATES[b], "before": raw[a][b], "after": raw[a][b] + change}
        for a, b, change in operations
    ]
    return {
        "label": "Four-cell stress test · not observed migration",
        "state": state,
        "cells": cells,
        "workers_per_cell": m,
        "max_relative_edit": best,
        "net_before": current,
        "net_after": current + m * delta,
        "gain_before": original,
        "gain_after": gains(current + m * delta),
        "one_less_gain": gains(current + (m - 1) * delta),
    }


def replay_exchange(panel, record, world=World()):
    """Independent check by editing the full integer table and routing each flow again."""
    if world.worker_changes or (world.graph, world.strength, world.edges) != ("acs20", 1.0, ()):
        raise ValueError("expected 2016–20 defaults")
    raw = flows()[2]
    rows = [list(row) for row in raw]
    for e in record["cells"]:
        u, i = position(e["work"]), position(e["home"])
        if (
            u == i
            or e["before"] != rows[u][i]
            or not rows[u][i]
            or type(e["after"]) is not int
            or e["after"] <= 0
        ):
            raise ValueError("invalid change")
        rows[u][i] = e["after"]
    if list(map(sum, rows)) != list(map(sum, raw)) or list(map(sum, zip(*rows))) != list(
        map(sum, zip(*raw))
    ):
        raise ValueError("changed worker marginals")
    shifts = [
        fsum(x * row[i] / sum(row) for x, row in zip(panel.excess, rows)) - panel.excess[i]
        for i in range(N)
    ]
    if abs(fsum(shifts)) > 1e-6:
        raise ArithmeticError("reassigned workload not conserved")
    s = record["state"]
    return panel.contract(s, world).forecast(panel.sample(s, world, shifts=shifts))
