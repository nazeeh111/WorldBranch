"""A portable, finite market for capacity decisions. No executable expressions or user code in a world.

All workloads, weights and money amounts in the input are integers. Margins
are compared on weighted sums before dividing for display. In each scenario
agents first cover their own workload, then sell idle regular capacity in
route order. Only the named buyer is considering a new order.
"""

from __future__ import annotations

import re
from datetime import datetime
from functools import lru_cache
from math import fsum

from .engine import Checkpoint, fork, integer
from .world import Panel, position, routing

MAXIMUM = 100000
SCHEMA = "worldbranch.market/1"


def _keys(x, keys):
    if not isinstance(x, dict) or set(x) != set(keys.split()):
        raise ValueError("expected exactly these fields: " + keys)


def _items(x, low, high, label):
    if not isinstance(x, list) or not low <= len(x) <= high:
        raise ValueError(f"{label} must have {low} through {high} rows")
    return x


def _text(x, label, cap):
    if (
        not isinstance(x, str)
        or len(x) > cap
        or not x.strip()
        or not x.isascii()
        or not x.isprintable()
    ):
        raise ValueError(f"use 1 to {cap} printable ASCII characters for {label}")
    return x


def _stamp(x):
    if not isinstance(x, str) or not re.fullmatch(
        r"[1-9][0-9]{3}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", x
    ):
        raise ValueError("expected a UTC timestamp with seconds and Z")
    return datetime.fromisoformat(x)


def validate(spec):
    """Reject incomplete inputs, ineligible evidence and routes without strict trade incentives."""
    _keys(spec, "schema title evidence issued buyer agents links scenarios block slot_cents seed")
    if spec["schema"] != SCHEMA:
        raise ValueError("unknown market schema")
    _text(spec["title"], "title", 80)
    _text(spec["evidence"], "evidence", 400)
    when = _stamp(spec["issued"])
    for k in ("block", "slot_cents"):
        integer(spec[k], k, 1, MAXIMUM)
    integer(spec["seed"], "seed", 0, 2**32 - 1)
    agents = {}
    for r in _items(spec["agents"], 2, 12, "agents"):
        _keys(r, "name capacity rush_cents")
        name = _text(r["name"], "agent name", 16)
        if not re.fullmatch("[A-Za-z][A-Za-z0-9_-]{0,15}", name) or name in agents:
            raise ValueError("use unique alphanumeric agent names starting with a letter")
        integer(r["capacity"], "regular slots", 0, MAXIMUM)
        integer(r["rush_cents"], "rush cents", 1, MAXIMUM)
        agents[name] = r
    buyer = _text(spec["buyer"], "buyer", 16)
    if buyer not in agents:
        raise ValueError("choose the buyer from the agents")
    pairs = set()
    for link in _items(spec["links"], 0, 48, "links"):
        _keys(link, "seller customer units price_cents cost_cents")
        source, target = link["seller"], link["customer"]
        if (
            not isinstance(source, str)
            or not isinstance(target, str)
            or source not in agents
            or target not in agents
            or source == target
            or (source, target) in pairs
        ):
            raise ValueError("use distinct agents and unique directed routes")
        pairs.add((source, target))
        integer(link["units"], "route capacity", 0, MAXIMUM)
        integer(link["cost_cents"], "handling cost", 0, MAXIMUM)
        integer(
            link["price_cents"],
            "trade price",
            link["cost_cents"] + 1,
            agents[target]["rush_cents"] - 1,
        )
    observed = set()
    for x in _items(spec["scenarios"], 1, 80, "scenarios"):
        _keys(x, "id observed released weight load")
        name = _text(x["id"], "scenario ID", 48)
        if name in observed:
            raise ValueError("repeated scenario ID")
        observed.add(name)
        if not _stamp(x["observed"]) <= _stamp(x["released"]) <= when:
            raise ValueError("each scenario must be observed and then released by issue time")
        integer(x["weight"], "scenario weight", 1, 100)
        for load in _items(x["load"], len(agents), len(agents), "load"):
            integer(load, "load", 0, MAXIMUM)
    return Checkpoint.freeze(spec)


def clear(spec, scenario, buy, *, exclude=None, connected=True):
    """Clear one shock. An agent never lends purchased slots or resells incoming service."""
    actors = spec["agents"]
    idx = {k["name"]: i for i, k in enumerate(actors)}
    owner = idx[spec["buyer"]]
    fee = spec["slot_cents"] * spec["block"] if buy else 0
    needs = []
    spare = []
    cash = [0] * len(actors)
    cash[owner] = fee
    trades = []
    for i, (agent, q) in enumerate(zip(actors, scenario["load"], strict=True)):
        gap = q - agent["capacity"]
        needs.append(max(0, gap - (spec["block"] if i == owner and buy else 0)))
        spare.append(max(0, -gap))
    handling = 0
    if connected:
        for k, link in enumerate(spec["links"]):
            if k == exclude:
                continue
            i, j = idx[link["seller"]], idx[link["customer"]]
            n = min(spare[i], needs[j], link["units"])
            if not n:
                continue
            spare[i] -= n
            needs[j] -= n
            cash[i] -= n * (link["price_cents"] - link["cost_cents"])
            cash[j] += n * link["price_cents"]
            handling += n * link["cost_cents"]
            trades.append([k, n])
    rush = [a["rush_cents"] * n for a, n in zip(actors, needs)]
    settled = [x + y for x, y in zip(cash, rush)]
    if sum(settled) != fee + handling + sum(rush):
        raise ArithmeticError("internal credits and debits failed to cancel")
    return {
        "id": scenario["id"],
        "weight": scenario["weight"],
        "accounts": settled,
        "buyer": settled[owner],
        "system": sum(settled),
        "rush": needs,
        "trades": trades,
    }


def _branch(state, action, tape):
    scenarios = state["scenarios"]
    scenario = scenarios[(tape.seed + tape.trial) % len(scenarios)]
    return clear(state, scenario, action["reserve"], connected=action["connected"])


def _summary(a, b):
    if any((x["id"], x["weight"]) != (y["id"], y["weight"]) for x, y in zip(a, b, strict=True)):
        raise ArithmeticError("unmatched scenarios")
    denominator = sum(x["weight"] for x in a)

    def mean(items):
        return sum(t["weight"] * value for t, value in zip(a, items, strict=True)) / denominator

    out = {}
    for field in ("buyer", "system"):
        v = [x[field] - y[field] for x, y in zip(a, b)]
        gain = mean(v)
        out[field] = {
            "wait": mean(x[field] for x in a),
            "reserve": mean(y[field] for y in b),
            "gain": gain,
            "action": "reserve" if gain > 0 else "wait",
            "probability": mean(int(x > 0) for x in v),
            "regret_wait": mean(max(0, x) for x in v),
            "regret_reserve": mean(max(0, -x) for x in v),
        }
    out["agents"] = [
        mean(x["accounts"][i] - y["accounts"][i] for x, y in zip(a, b))
        for i in range(len(a[0]["accounts"]))
    ]
    if abs(fsum(out["agents"]) - out["system"]["gain"]) > 1e-4:
        raise ArithmeticError("agent accounts failed")
    return out


def simulate(spec, *, budget=8000):
    """Check a finite world, then test every single-link cut and complete isolation.

    The budget counts calls to clear(), including the link ablations. All
    branches are enumerated exactly once for each input scenario.
    """
    cp = validate(spec)
    n = len(spec["scenarios"])
    calls = (4 + 2 * len(spec["links"])) * n
    if integer(budget, "market budget", 1, 100000) < calls:
        raise ValueError(f"market requires {calls} branch evaluations")
    graph = {}
    for connected, key in [(True, "linked"), (False, "alone")]:
        for purchase, label in [(False, "wait"), (True, "reserve")]:
            graph[key + "_" + label] = {"reserve": purchase, "connected": connected}
    run = fork(cp, graph, _branch, seed=spec["seed"], draws=n, budget=budget)
    paired = run["branches"]
    worlds = {k: _summary(paired[k + "_wait"], paired[k + "_reserve"]) for k in ("linked", "alone")}
    cuts = []
    for i, _ in enumerate(spec["links"]):
        rows = [
            [clear(spec, x, buy, exclude=i) for x in spec["scenarios"]] for buy in (False, True)
        ]
        r = _summary(*rows)
        cuts.append(
            {
                "link": i,
                "gain": r["buyer"]["gain"],
                "action": r["buyer"]["action"],
                "flips": r["buyer"]["action"] != worlds["linked"]["buyer"]["action"],
            }
        )
    a, b = (worlds[k]["buyer"]["gain"] for k in ("linked", "alone"))
    flips = (a > 0) != (b > 0)
    return {
        "label": "Conditional capacity exchange. Historical evidence may only inform the scenarios.",
        "worlds": worlds,
        "cuts": cuts,
        "reversal": flips,
        "calls": calls,
        "threshold": -b / (a - b) if flips else None,
        "max_slot_cents": spec["slot_cents"] + a / spec["block"],
        "trace": run,
    }


@lru_cache(maxsize=1)
def _example():
    from .archive import as_of
    from .pool import demand

    p = Panel(as_of("2025-02-06"))
    names = ["NY", "NJ", "CT", "PA", "MA"]
    source = p.origin.current.source
    terms = p.contract("NY")
    actors = [{"name": s, "capacity": p.contract(s).capacity, "rush_cents": 1203} for s in names]
    links = [
        {
            "seller": s,
            "customer": "NY",
            "units": round(p.contract(s).capacity * routing()[position(s)][position("NY")]),
            "price_cents": 1002,
            "cost_cents": 802,
        }
        for s in names[1:]
    ]
    support = []
    for (a, b), row in zip(p.origin.pairs, demand(p), strict=True):
        support.append(
            {
                "id": a.week.isoformat(),
                "observed": a.source["released_at"],
                "released": b.source["released_at"],
                "weight": 1,
                "load": [round(row[position(s)]) for s in names],
            }
        )
    spec = {
        "schema": SCHEMA,
        "title": "New York overflow desk",
        "evidence": "NY plus four largest simulated lenders on 2025-02-06. DOL advance and prior residence reports, Census 2016-20 worker shares. Loads and link limits rounded. Hypothetical trades. Origin "
        + source["url"],
        "issued": source["released_at"],
        "buyer": "NY",
        "agents": actors,
        "links": links,
        "scenarios": support,
        "block": terms.block,
        "slot_cents": terms.price_cents,
        "seed": 1701,
    }
    return validate(spec)


def example():
    """The four most active lenders in a selected historical scenario, in the original clearing order."""
    return _example().thaw()
