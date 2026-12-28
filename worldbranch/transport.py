"""Cost-directed changes to integer commuting tables with every geographic margin fixed.

Only the focal home column enters the linear objective. Other columns can
carry compensating flows along arbitrary alternating paths. All capacities are
integer, so every successful search returns a replayable table.
"""

from __future__ import annotations

import csv
from collections import deque
from dataclasses import replace
from functools import lru_cache
from hashlib import sha256
from math import fsum, isqrt

from .engine import integer
from .geo import DATA, STATES
from .world import N, World, flows, position

SCALE = 10_000
PRECISION_SHA = "d1dbfaa73a621527a7ac452fdbb805d5db2bdee1002279a7fc3c3afa1d581bd7"


@lru_cache(maxsize=1)
def precision():
    path = DATA / "precision.csv"
    if sha256(path.read_bytes()).hexdigest() != PRECISION_SHA:
        raise ValueError("survey margin table changed")
    matrix = [[0] * N for _ in STATES]
    seen = set()
    with path.open() as f:
        for row in csv.DictReader(f):
            u, i = position(row["work"]), position(row["home"])
            if (u, i) in seen:
                raise ValueError("duplicate margin")
            seen.add((u, i))
            matrix[u][i] = integer(int(row["sumsq_2020"]), "sum of squared margins")
    return tuple(tuple(r) for r in matrix)


def limit(before, level, scale, squares):
    if not before:
        return 0
    if scale == "relative":
        return before * level // SCALE
    if scale == "survey":
        return isqrt(squares * level * level) // SCALE
    raise ValueError("choose relative or survey")


def bounds(table, home, level, scale, squares):
    # The diagonal is fixed. A present corridor must remain strictly positive.
    caps = [
        limit(row[home], level, scale, squares[u][home]) if u != home else 0
        for u, row in enumerate(table)
    ]
    return [min(k, max(0, row[home] - 1)) for k, row in zip(caps, table)], caps


def column_plan(scores, down, up):
    """Favorable relaxation. Ignore compensation in all other columns."""
    order = sorted(range(len(scores)), key=scores.__getitem__)
    low, high = 0, len(scores) - 1
    change = [0] * len(scores)
    while scores[order[low]] < scores[order[high]]:
        a, b = order[low], order[high]
        moved = min(down[a] + change[a], up[b] - change[b])
        change[a] -= moved
        change[b] += moved
        if change[a] == -down[a]:
            low += 1
        if change[b] == up[b]:
            high -= 1
        if low >= high:
            break
    return change


def _augment(residual, source, sink, bound):
    """Integral max flow in a residual graph, truncated at bound. Reverse arcs can repair choices."""
    n = len(residual)
    total = 0
    while total < bound:
        depth = [-1] * n
        depth[source] = 0
        active = deque([source])
        while active:
            u = active.popleft()
            if depth[sink] >= 0 and depth[u] >= depth[sink]:
                break
            for v, a in residual[u].items():
                if a > 0 and depth[v] < 0:
                    depth[v] = depth[u] + 1
                    active.append(v)
        if depth[sink] < 0:
            break
        paths = [
            iter([v for v, x in r.items() if x > 0 and depth[v] == depth[k] + 1])
            for k, r in enumerate(residual)
        ]
        edge = [next(p, None) for p in paths]

        def forward(u, amount):
            if u == sink:
                return amount
            while edge[u] is not None:
                v = edge[u]
                if residual[u][v]:
                    sent = forward(v, min(amount, residual[u][v]))
                    if sent:
                        residual[u][v] -= sent
                        residual[v][u] += sent
                        return sent
                edge[u] = next(paths[u], None)
            return 0

        while total < bound:
            sent = forward(source, bound - total)
            if not sent:
                break
            total += sent
    return total


def _residual(table, home, level, scale, squares):
    n = len(table)
    graph = [{} for _ in range(2 * n + 1)]
    for u, row in enumerate(table):
        for j, current in enumerate(row):
            if j == home or j == u or not current:
                continue
            cap = limit(current, level, scale, squares[u][j])
            if cap:
                graph[u][n + j] = cap
                graph[n + j][u] = min(cap, current - 1)
    return graph


def _profitable(graph, delta, down, up, scores):
    """Find a strict improvement, or certify that no positive residual cycle exists."""
    # Nonfocal arcs have zero reward. Search from every possible donor in
    # increasing score order. An earlier donor can use any already visited path.
    visited = set()
    n = len(delta)
    for start in sorted(range(n), key=scores.__getitem__):
        if start in visited or delta[start] <= -down[start]:
            continue
        visited.add(start)
        queue = deque([start])
        while queue:
            u = queue.popleft()
            if u < n and delta[u] < up[u] and scores[u] > scores[start]:
                return start, u
            for v, units in graph[u].items():
                if units > 0 and v not in visited:
                    visited.add(v)
                    queue.append(v)
    return None


def optimize(table, home, level, scale, squares, scores):
    """Maximize one signed shift over all feasible integer changes, from the observed table."""
    n = len(table)
    down, up = bounds(table, home, level, scale, squares)
    graph = _residual(table, home, level, scale, squares)
    delta = [0] * n
    source = 2 * n
    # Each receiver is filled as far as possible from lower-valued donors.
    order = sorted(range(n), key=scores.__getitem__)
    for v in reversed(order):
        if delta[v] >= up[v] or scores[v] == scores[order[0]]:
            continue
        donors = {
            u: down[u] + delta[u] for u in order if scores[u] < scores[v] and delta[u] > -down[u]
        }
        if not donors:
            continue
        graph[source] = donors.copy()
        for u in donors:
            graph[u][source] = 0
        delta[v] += _augment(graph, source, v, up[v] - delta[v])
        for u in donors:
            delta[u] -= graph[u].pop(source)
        graph[source] = {}
    # A strict residual cycle would improve the proposed table. Cancel any
    # remaining ones. Bounded integer capacities imply finitely many tables.
    while pair := _profitable(graph, delta, down, up, scores):
        a, b = pair
        amount = min(delta[a] + down[a], up[b] - delta[b])
        sent = _augment(graph, a, b, amount)
        if not sent:
            raise ArithmeticError("invalid residual improvement")
        delta[a] -= sent
        delta[b] += sent
    changes = []
    for u, row in enumerate(table):
        for j, before in enumerate(row):
            if j == home:
                diff = delta[u]
            elif n + j in graph[u]:
                diff = limit(before, level, scale, squares[u][j]) - graph[u][n + j]
            else:
                diff = 0
            if diff:
                changes.append((u, j, diff))
    return changes


def verify_optimum(table, home, level, scale, squares, scores, changes):
    """Independently reconstruct all residual edges. Return the attainable objective change."""
    n = len(table)
    out = [list(r) for r in table]
    seen = set()
    for u, j, diff in changes:
        if (u, j) in seen or u == j or type(diff) is not int or not diff:
            raise ValueError("invalid edit")
        seen.add((u, j))
        out[u][j] += diff
    graph = [[] for _ in range(n * 2)]
    for u, row in enumerate(out):
        for j, x in enumerate(row):
            before = table[u][j]
            if bool(before) != bool(x) or x < 0:
                raise ValueError("support changed")
            if j == u or not x:
                continue
            bound = limit(before, level, scale, squares[u][j])
            if abs(x - before) > bound:
                raise ValueError("outside specified box")
            if x < before + bound:
                graph[u].append(n + j)
            if x > max(1, before - bound):
                graph[n + j].append(u)
    if [sum(r) for r in out] != [sum(r) for r in table] or list(map(sum, zip(*out))) != list(
        map(sum, zip(*table))
    ):
        raise ValueError("worker margins changed")
    # A positive cycle must pass the focal column, leave through a donor and
    # return through a strictly higher-valued receiver. Check each start afresh.
    for start in graph[n + home]:
        visited = {n + home, start}
        q = [start]
        while q:
            v = q.pop()
            if v < n and scores[v] > scores[start] and n + home in graph[v]:
                raise ArithmeticError("a profitable alternating cycle remains")
            for k in graph[v]:
                if k not in visited:
                    visited.add(k)
                    q.append(k)
    return fsum((out[u][home] - row[home]) * scores[u] for u, row in enumerate(table))


def stress(panel, state, world=World(), *, scale="relative", ceiling=1000):
    """Return the smallest 1/10000 grid level switching the action up to a specified cap."""
    if world.graph != "acs20" or world.strength != 1.0 or world.edges or world.worker_changes:
        raise ValueError("start with full, unedited 2016–20 flows")
    integer(ceiling, "ceiling", 0, SCALE)
    if scale not in ("relative", "survey"):
        raise ValueError("choose relative or survey")
    table = flows()[2]
    squares = precision()
    i = position(state)
    c = panel.contract(state, world)
    local = panel.local[i]
    shift = panel.move(world)[i]

    def gain(d):
        return fsum(c.gain(max(0, x + d)) for x in local) / len(local)

    original = gain(shift)
    direction = -1 if original > 1e-9 else 1
    scores = [direction * x / sum(r) for x, r in zip(panel.excess, table)]

    def reverses(x):
        return (gain(shift + direction * x) > 1e-9) != (original > 1e-9)

    def test(level):
        down, up = bounds(table, i, level, scale, squares)
        plan = column_plan(scores, down, up)
        upper = fsum(v * x for v, x in zip(scores, plan))
        if not reverses(upper):
            return False, {
                "level": level,
                "type": "column bound",
                "signed_limit": upper,
                "limiting_gain": gain(shift + direction * upper),
            }
        edits = optimize(table, i, level, scale, squares, scores)
        amount = verify_optimum(table, i, level, scale, squares, scores, edits)
        if amount > upper + 1e-8:
            raise ArithmeticError("exceeded relaxation")
        return reverses(amount), {
            "level": level,
            "type": "residual optimum",
            "signed_limit": amount,
            "limiting_gain": gain(shift + direction * amount),
            "changes": [[STATES[u], STATES[j], k] for u, j, k in edits],
        }

    ok, high = test(ceiling)
    result = {
        "label": "Conditional stress test with fixed geographic margins",
        "state": state,
        "panel": panel.id,
        "scale": scale,
        "units_per_scale": SCALE,
        "ceiling": ceiling,
        "reversal": ok,
        "original_gain": original,
        "net_before": shift,
        "base": world.encode(),
    }
    if not ok:
        return {**result, "certificate": high}
    left, right = 0, ceiling
    low = None
    while right - left > 1:
        middle = (left + right) // 2
        ok, record = test(middle)
        if ok:
            right, high = middle, record
        else:
            left, low = middle, record
    if low is None:
        low = test(left)[1]
    patched = replace(world, worker_changes=high["changes"])
    after = panel.move(patched)[i]
    if abs(after - shift - direction * high["signed_limit"]) > 1e-7 or (gain(after) > 1e-9) == (
        original > 1e-9
    ):
        raise ArithmeticError("witness failed the full routing check")
    return {
        **result,
        "level": right,
        "previous": low,
        "witness": high,
        "world": patched.encode(),
        "net_after": after,
        "gain_after": gain(after),
        "workers_reassigned": sum(k for u, j, k in high["changes"] if k > 0),
    }
