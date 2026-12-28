"""Dated workloads, aggregate commuting networks and a transparent capacity contract."""

from __future__ import annotations

import csv
from dataclasses import asdict, dataclass
from functools import cached_property, lru_cache
from hashlib import sha256
from math import fsum, isfinite
from statistics import median

from .archive import Origin
from .engine import Tape, digest, integer, quantile
from .geo import DATA, STATES

INDEX = {s: i for i, s in enumerate(STATES)}
N = len(STATES)
GRAPHS = ("acs20", "acs15", "none", "shuffle")


def bounded(x, label, lo, hi):
    if type(x) not in (int, float) or not isfinite(x) or not lo <= x <= hi:
        raise ValueError(f"{label} must be in [{lo}, {hi}]")
    return float(x)


@dataclass(frozen=True)
class World:
    """Transfer a share of excess counts along ACS edges, retaining all removed mass."""

    graph: str = "acs20"
    strength: float = 1.0
    seed: int = 1701
    # Work-to-home edge attenuations, e.g. (("NY", "NJ", 0.2),).
    edges: tuple[tuple[str, str, float], ...] = ()
    capacity_scale: float = 1.0
    block_share: float = 0.15
    price_cents: int = 802
    rush_cents: int = 1203
    # Integer edits on the newer worker matrix, preserving the margins and diagonal.
    worker_changes: tuple[tuple[str, str, int], ...] = ()

    def __post_init__(self):
        if self.graph not in GRAPHS:
            raise ValueError("unknown graph")
        integer(self.seed, "seed", 0, 2**32 - 1)
        for key, lo, hi in [
            ("strength", 0, 1),
            ("capacity_scale", 0.1, 3),
            ("block_share", 0.01, 1),
        ]:
            object.__setattr__(self, key, bounded(getattr(self, key), key, lo, hi))
        integer(self.price_cents, "price_cents", 1, 10**6)
        integer(self.rush_cents, "rush_cents", self.price_cents + 1, 10**6)
        edits = {}
        if not isinstance(self.edges, (list, tuple)):
            raise ValueError("expected a list of edges")
        for edge in self.edges:
            if not isinstance(edge, (list, tuple)) or len(edge) != 3:
                raise ValueError("each edge needs a work state, a home state and a multiplier")
            work, home, factor = edge
            if work not in STATES or home not in STATES or work == home or (work, home) in edits:
                raise ValueError("unknown, self or duplicate edge")
            edits[work, home] = bounded(factor, "edge weight", 0, 1)
        object.__setattr__(self, "edges", tuple((*e, w) for e, w in sorted(edits.items())))

        if not isinstance(self.worker_changes, (tuple, list)):
            raise ValueError("expected a list of worker changes")
        changes = {}
        for cell in self.worker_changes:
            if not isinstance(cell, (list, tuple)) or len(cell) != 3:
                raise ValueError("each change needs two states and a signed worker count")
            i, j, amount = cell
            if i not in STATES or j not in STATES or i == j or (i, j) in changes:
                raise ValueError("invalid, repeated or internal worker route")
            if not integer(amount, "worker change", -(10**8), 10**8):
                raise ValueError("omit zero worker changes")
            changes[i, j] = amount
        delta = tuple((*k, v) for k, v in sorted(changes.items()))
        object.__setattr__(self, "worker_changes", delta)
        if delta:
            if self.graph != "acs20":
                raise ValueError("worker changes require the 2016–20 table")
            worker_table(delta)

    @classmethod
    def read(cls, obj):
        if not isinstance(obj, dict) or set(obj) - cls.__dataclass_fields__.keys():
            raise ValueError("invalid world fields")
        return cls(**obj)

    def encode(self):
        obj = {**asdict(self), "edges": [list(e) for e in self.edges]}
        if not self.worker_changes:
            # Keep the exact identities of all already published forecasts.
            del obj["worker_changes"]
        else:
            obj["worker_changes"] = [list(e) for e in self.worker_changes]
        return obj


@dataclass(frozen=True)
class Contract:
    capacity: int
    block: int
    price_cents: int
    rush_cents: int

    def __post_init__(self):
        integer(self.capacity, "capacity", 0, 10**9)
        integer(self.block, "block", 1, 10**9)
        integer(self.price_cents, "price_cents", 1, 10**6)
        integer(self.rush_cents, "rush_cents", self.price_cents + 1, 10**6)

    @property
    def cutoff(self):
        """The first *integer* count at which the block is strictly cheaper."""
        return self.capacity + (self.block * self.price_cents) // self.rush_cents + 1

    def cost(self, count, reserve):
        if not isfinite(count) or count < 0:
            raise ValueError("invalid workload")
        slots = self.block if reserve else 0
        return (
            slots * self.price_cents + self.rush_cents * max(0, count - self.capacity - slots)
        ) / 100

    def gain(self, count):
        used = min(self.block, max(0, count - self.capacity))
        return (self.rush_cents * used - self.price_cents * self.block) / 100

    def forecast(self, values):
        n = len(values)
        if not n:
            raise ValueError("empty sample")
        wait = fsum(self.cost(x, False) for x in values) / n
        reserve = fsum(self.cost(x, True) for x in values) / n
        gain = fsum(self.gain(x) for x in values) / n
        return {
            "mean": fsum(values) / n,
            "median": median(values),
            "lo": quantile(values, 0.1),
            "hi": quantile(values, 0.9),
            "probability": sum(x >= self.cutoff for x in values) / n,
            "wait": wait,
            "reserve": reserve,
            "gain": gain,
            "action": "reserve" if gain > 1e-9 else "wait",
        }

    def switch(self, values):
        """Smallest additive workload shift at break-even. Strict purchase above any plateau."""
        # The positive-part spread is piecewise linear. Sweep right to left
        # so the selected root is the right end of any tie interval.
        events = sorted(
            [(self.capacity - x, -1) for x in values]
            + [(self.capacity + self.block - x, 1) for x in values],
            reverse=True,
        )
        x = events[0][0]
        need = (self.rush_cents - self.price_cents) * self.block * len(values) / self.rush_cents
        slope = 0
        for y, turn in events:
            if slope > 0 and need <= (x - y) * slope + 1e-10:
                return x - need / slope
            need -= (x - y) * slope
            slope += turn
            x = y
        raise ArithmeticError("no switch within the support")


@lru_cache(maxsize=1)
def flows():
    raw = (DATA / "flows.csv").read_bytes()
    tables = [[[0] * N for _ in STATES] for _ in range(2)]
    seen = set()
    for row in csv.DictReader(raw.decode().splitlines()):
        i, j = INDEX[row["work"]], INDEX[row["home"]]
        if (i, j) in seen:
            raise ValueError("duplicate corridor")
        seen.add((i, j))
        for t, field in zip(tables, ("workers_2015", "workers_2020")):
            t[i][j] = integer(int(row[field]), "workers")
    if [sum(map(sum, t)) for t in tables] != [143522595, 153579419]:
        raise ValueError("Census totals do not reconcile")
    return sha256(raw).hexdigest(), *(tuple(tuple(row) for row in t) for t in tables)


@lru_cache(maxsize=32)
def worker_table(changes):
    raw = flows()[2]
    patched = [list(row) for row in raw]
    for work, home, m in changes:
        i, j = INDEX[work], INDEX[home]
        if raw[i][j] == 0 or raw[i][j] + m <= 0:
            raise ValueError("worker changes must preserve the positive corridors")
        patched[i][j] += m
    if list(map(sum, patched)) != list(map(sum, raw)) or list(map(sum, zip(*patched))) != list(
        map(sum, zip(*raw))
    ):
        raise ValueError("worker changes must preserve all workplace and home totals")
    return tuple(tuple(r) for r in patched)


@lru_cache(maxsize=64)
def routing(graph="acs20", seed=1701, worker_changes=()):
    """Full row-stochastic matrix. Shuffle retains each sender's own share and weight multiset."""
    if graph not in GRAPHS:
        raise ValueError("unknown graph")
    counts = (
        worker_table(worker_changes) if worker_changes else flows()[1 if graph == "acs15" else 2]
    )
    out = []
    for i, row in enumerate(counts):
        size = sum(row)
        pr = [x / size for x in row]
        if graph == "none":
            pr = [float(i == j) for j in range(N)]
        if graph == "shuffle":
            keys = [j for j in range(N) if j != i]
            tape = Tape(seed, i)
            for j, k in zip(keys, sorted(keys, key=lambda k: tape.uniform("destination", k))):
                pr[j] = row[k] / size
        out.append(tuple(pr))
    return tuple(out)


def position(state):
    if state not in STATES:
        raise ValueError(f"unknown state {state}")
    return INDEX[state]


class Panel:
    """Fit an empirical joint distribution of revisions at one origin."""

    def __init__(self, origin: Origin, *, clip=True):
        self.origin = origin
        if len(origin.pairs) < 4:
            raise ValueError("need four mature pairs")
        self.advance = origin.current.advance
        self.history = tuple(tuple(b.prior[i] for a, b in origin.pairs) for i in range(N))
        self.past = tuple(tuple(a.advance[i] for a, b in origin.pairs) for i in range(N))
        # A reported zero cannot anchor a multiplicative revision. Preserve the raw
        # count, use the residence history for that target, and suppress its exports.
        self.clip = clip
        self.levels = tuple(median(row[-8:]) for row in self.history)

        def revision(p, r):
            ratio = r / p if p else 1.0
            return max(0.5, min(1.5, ratio)) if clip else ratio

        self.local = tuple(
            tuple(
                x * revision(p, r) if x else float(r) for r, p in zip(self.history[i], self.past[i])
            )
            for i, x in enumerate(self.advance)
        )
        normal = [median(row[-8:]) for row in self.past]
        if not sum(normal):
            raise ValueError("zero national baseline")
        trend = sum(x or normal[i] for i, x in enumerate(self.advance)) / sum(normal)
        self.normal = tuple(n * trend for n in normal)
        # Keep a non-negative lower bound in every joint shock, even under full rerouting.
        self.excess = tuple(
            min(min(self.local[i]), max(0, x - trend * normal[i]))
            for i, x in enumerate(self.advance)
        )

    @cached_property
    def id(self):
        return digest(
            {
                "model": "revision-transport/1",
                "sources": self.origin.id,
                "flows": flows()[0],
                "clip": self.clip,
            }
        )

    def contract(self, state, world=World()):
        level = self.levels[position(state)]
        return Contract(
            round(level * world.capacity_scale),
            max(1, round(level * world.block_share)),
            world.price_cents,
            world.rush_cents,
        )

    def move(self, world=World()):
        """A single transshipment. Each edge appears once as a debit and once as a credit."""
        if world.graph == "none" or not world.strength:
            return (0.0,) * N
        edits = {(INDEX[src], INDEX[dst]): w for src, dst, w in world.edges}
        graph = routing(world.graph, world.seed, world.worker_changes)
        terms = [[] for _ in STATES]
        for i, volume in enumerate(self.excess):
            if not volume:
                continue
            gross = volume * world.strength
            for j, p in enumerate(graph[i]):
                if i != j and p:
                    shift = gross * p * edits.get((i, j), 1.0)
                    terms[i].append(-shift)
                    terms[j].append(shift)
        result = tuple(map(fsum, terms))
        if abs(fsum(result)) > 1e-7 or any(min(x) + d < -1e-8 for x, d in zip(self.local, result)):
            raise ArithmeticError("transport violates conservation")
        return result

    def effects(self, state, world=World()):
        """Signed contribution of each incident corridor to the target office."""
        i = position(state)
        graph = routing(world.graph, world.seed, world.worker_changes)
        edits = {(src, dst): w for src, dst, w in world.edges}
        counts = (
            worker_table(world.worker_changes)
            if world.worker_changes
            else flows()[1 if world.graph == "acs15" else 2]
        )
        effects = []
        for k in range(N):
            if k == i:
                continue
            for u, v, sign in ((k, i, 1), (i, k, -1)):
                a, b = STATES[u], STATES[v]
                weight = graph[u][v] * world.strength * edits.get((a, b), 1.0)
                if weight:
                    effects.append(
                        {
                            "work": a,
                            "home": b,
                            "rate": weight,
                            "workers": counts[u][v] if world.graph != "shuffle" else None,
                            "excess": self.excess[u],
                            "impact": sign * weight * self.excess[u],
                        }
                    )
        return sorted(effects, key=lambda x: -abs(x["impact"]))

    def sample(self, state, world=World(), *, shifts=None):
        i = position(state)
        shift = (shifts if shifts is not None else self.move(world))[i]
        return [max(0.0, x + shift) for x in self.local[i]]
