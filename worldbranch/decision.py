"""Issue, replay and challenge one decision. No lookup of a future report here."""

from __future__ import annotations

from dataclasses import asdict, replace
from math import fsum

from .archive import Origin
from .engine import Checkpoint, Tape, digest, fork, integer, quantile
from .geo import CENSUS, NAMES, WAGE
from .world import Contract, Panel, World, flows, position


def _n(x):
    return round(x, 9) if isinstance(x, float) else x


def _rounded(row):
    return {k: _n(v) for k, v in row.items()}


def _summary(contract, values):
    return _rounded(contract.forecast(values))


def issue(origin: Origin | Panel, state: str, world: World = World()) -> Checkpoint:
    """Freeze the entire finite predictive distribution and the cost decision."""
    p = origin if isinstance(origin, Panel) else Panel(origin)
    current = p.origin.current
    i = position(state)
    contract = p.contract(state, world)
    effects = p.effects(state, world)
    delta = fsum(e["impact"] for e in effects)
    scenarios = []
    for h, (a, b) in enumerate(p.origin.pairs):
        x = p.local[i][h]
        scenarios.append(
            {
                "week": a.week.isoformat(),
                "advance": a.advance[i],
                "residence": b.prior[i],
                "known_on": b.released.isoformat(),
                "local": _n(x),
                "count": _n(max(0.0, x + delta)),
            }
        )
    values = [s["count"] for s in scenarios]
    return Checkpoint.freeze(
        {
            "schema": "worldbranch.claims/1",
            "panel": p.id,
            "state": state,
            "name": NAMES[state],
            "origin": current.source,
            "sources": p.origin.sources,
            "world": world.encode(),
            "advance": current.advance[i],
            "estimate_marker": current.stars[i],
            "zero_fallback": current.advance[i] == 0,
            "prior": current.prior[i],
            "level": p.levels[i],
            "excess": _n(p.excess[i]),
            "flows": flows()[0],
            "clip": p.clip,
            "terms": asdict(contract),
            "references": {"2015": CENSUS.format(2015), "2020": CENSUS.format(2020), "wage": WAGE},
            "net": _n(delta),
            "scenarios": scenarios,
            "forecast": _summary(contract, values),
            "cutoff": contract.cutoff,
            "switch_shift": _n(contract.switch(p.local[i])),
            "effects": [_rounded(e) for e in effects],
        }
    )


def verify(snapshot: Checkpoint):
    data = snapshot.thaw()
    if data.get("schema") != "worldbranch.claims/1":
        raise ValueError("unsupported forecast")
    contract = Contract(**data["terms"])
    forecast = _summary(contract, [s["count"] for s in data["scenarios"]])
    if forecast != data["forecast"] or contract.cutoff != data["cutoff"]:
        raise ValueError("forecast and frozen support disagree")
    return data


def _branch(state, reserve, tape):
    # A balanced tape enumerates each prior week once per complete pass.
    support = state["support"]
    n = len(support)
    start = Tape(tape.seed, tape.trial // n).index(n, "rotation")
    shock = support[(start + tape.trial) % n]
    demand = shock["count"]
    contract = Contract(**state["terms"])
    overflow = max(0, demand - contract.capacity)
    bought = contract.block if reserve else 0
    used = min(bought, overflow)
    return _rounded(
        {
            "week": shock["week"],
            "demand": demand,
            "regular": min(demand, contract.capacity),
            "reserved": bought,
            "used": used,
            "idle": bought - used,
            "rush": overflow - used,
            "cost": contract.cost(demand, reserve),
        }
    )


def replay(snapshot: Checkpoint, *, draws=None, budget=4096):
    data = verify(snapshot)
    state = Checkpoint.freeze(
        {"parent": snapshot.id, "support": data["scenarios"], "terms": data["terms"]}
    )
    n = len(data["scenarios"]) if draws is None else draws
    result = fork(
        state,
        {"wait": False, "reserve": True},
        _branch,
        seed=data["world"]["seed"],
        draws=n,
        budget=budget,
    )
    wait = result["branches"]["wait"]
    reserve = result["branches"]["reserve"]
    if any((a["week"], a["demand"]) != (b["week"], b["demand"]) for a, b in zip(wait, reserve)):
        raise ArithmeticError("branch shocks do not match")
    gains = [a["cost"] - b["cost"] for a, b in zip(wait, reserve)]
    return {
        "forecast_id": snapshot.id,
        "pairing": digest([(a["week"], a["demand"]) for a in wait]),
        "trace": result,
        "gain": _n(fsum(gains) / n),
        "gain_interval": [_n(quantile(gains, q)) for q in (0.1, 0.9)],
    }


def score(snapshot: Checkpoint, observed: int):
    """Score the original support. Observed workload is never used to select the action."""
    integer(observed, "observation", 0, 10**8)
    data = verify(snapshot)
    pred = data["forecast"]
    c = Contract(**data["terms"])
    event = int(observed >= c.cutoff)
    cost = c.cost(observed, pred["action"] == "reserve")
    opt = min(c.cost(observed, True), c.cost(observed, False))
    return _rounded(
        {
            "forecast_id": snapshot.id,
            "observed": observed,
            "event": event,
            "brier": (pred["probability"] - event) ** 2,
            "absolute_error": abs(pred["median"] - observed),
            "covered": pred["lo"] <= observed <= pred["hi"],
            "action": pred["action"],
            "cost": cost,
            "regret": cost - opt,
            "gain_vs_wait": c.cost(observed, False) - cost,
            "cheaper_action": "reserve" if event else "wait",
        }
    )


def worlds(world):
    """Fixed challenge set chosen without consulting outcomes."""
    return {
        "selected": world,
        "acs20": replace(world, graph="acs20", strength=1.0, edges=(), worker_changes=()),
        "acs15": replace(world, graph="acs15", strength=1.0, edges=(), worker_changes=()),
        "half": replace(world, graph="acs20", strength=0.5, edges=(), worker_changes=()),
        "none": replace(world, graph="none", strength=1.0, edges=(), worker_changes=()),
        "shuffle": replace(world, graph="shuffle", strength=1.0, edges=(), worker_changes=()),
    }


def _edits(effects, local, contract, action):
    # Each deletion returns a transfer to its source. For one destination,
    # deleting the largest helpful terms first is optimal by exchange.
    sign = 1 if action == "reserve" else -1
    keep = fsum(e["impact"] for e in effects)
    removed = []
    for e in effects:
        if sign * e["impact"] <= 0:
            continue
        previous = keep
        keep -= e["impact"]
        removed.append([e["work"], e["home"], 0.0])
        values = [max(0, x + keep) for x in local]
        if contract.forecast(values)["action"] != action:
            return {
                "remove": removed,
                "size": len(removed),
                "net": _n(keep),
                "previous_net": _n(previous),
                "new": _summary(contract, values),
            }
    return None


def challenge(panel: Panel, state, world=World()):
    """Search the dated alternatives and compute a falsifiable marginal-flow contrast."""
    original = issue(panel, state, world)
    data = original.thaw()
    i = position(state)
    terms = Contract(**data["terms"])
    local = panel.local[i]
    choices = worlds(world)
    rows = {}
    for label, w in choices.items():
        shift = panel.move(w)[i]
        pred = _summary(terms, [_n(max(0, x + shift)) for x in local])
        rows[label] = {
            "net": _n(shift),
            **pred,
            "world": w.encode(),
            "flips": pred["action"] != data["forecast"]["action"],
        }
    if rows["selected"]["action"] != data["forecast"]["action"]:
        raise ArithmeticError("unstable boundary")
    rivals = [k for k in ("acs20", "acs15", "half") if rows[k]["flips"]]
    rival = rivals[0] if rivals else None

    def by_edge(w):
        return {(e["work"], e["home"]): e for e in panel.effects(state, w)}

    actual = by_edge(world)

    def contrast(label):
        alt = by_edge(choices[label])
        differences = []
        for pair in sorted(set(actual) | set(alt)):
            a, b = actual.get(pair, {}), alt.get(pair, {})
            x, y = a.get("impact", 0), b.get("impact", 0)
            if abs(x - y) > 1e-12:
                differences.append(
                    _rounded(
                        {
                            "work": pair[0],
                            "home": pair[1],
                            "selected_rate": a.get("rate", 0),
                            "other_rate": b.get("rate", 0),
                            "selected_count": abs(x),
                            "other_count": abs(y),
                            "gap": abs(x - y),
                            "midpoint": (abs(x) + abs(y)) / 2,
                            "excess": a.get("excess", b.get("excess")),
                        }
                    )
                )
        return max(differences, key=lambda r: r["gap"], default=None)

    compare = rival or ("acs15" if rows["acs15"]["net"] != rows["selected"]["net"] else "half")
    g = rows["selected"]["gain"]
    other = rows[compare]["gain"]
    prob = -other / (g - other) if rival and g != other else None
    tilt = rows["acs20"]["net"]
    root = data["switch_shift"] / tilt if tilt else None
    advantages = [rows[k]["gain"] for k in ("selected", "acs20", "acs15", "half")]
    regret = {"wait": max(0, max(advantages)), "reserve": max(0, -min(advantages))}
    from .probe import design, envelope

    record = {
        "forecast_id": original.id,
        "worlds": rows,
        "alternative": rival,
        "compare": compare,
        "observation": contrast(compare),
        "mixture_break_even": _n(prob),
        "strength_break_even": _n(root) if root is not None and 0 <= root <= 1 else None,
        "regret_bounds": regret,
        "minimax": min(regret, key=regret.get),
        "deletion": _edits(list(actual.values()), local, terms, data["forecast"]["action"]),
        "envelope": envelope(actual.values(), local, terms),
    }
    from .rewire import exchange

    record["exchange"] = (
        exchange(panel, state, world)
        if not world.worker_changes
        and (world.graph, world.strength, world.edges) == ("acs20", 1.0, ())
        else None
    )
    record["probe"] = design(record)
    if (
        world.graph == "acs20"
        and not world.worker_changes
        and world.strength == 1
        and not world.edges
    ):
        from .transport import stress

        record["transport"] = {
            key: stress(panel, state, world, scale=key, ceiling=cap)
            for key, cap in [("relative", 1000), ("survey", 10000)]
        }
        if record["exchange"]:
            e = record["exchange"]
            e["world"] = replace(
                world,
                worker_changes=[
                    (row["work"], row["home"], row["after"] - row["before"]) for row in e["cells"]
                ],
            ).encode()
    return record


def interview(snapshot: Checkpoint, role="planner"):
    """Deterministic simulated explanations. No private testimony or LLM call."""
    data = verify(snapshot)
    state = data["name"]
    t = data["terms"]
    f = data["forecast"]
    if role == "planner":
        text = (
            f"With {t['capacity']:,} regular slots in {state}, I would "
            f"{'book the block' if f['action'] == 'reserve' else 'use rush cover'} under these prices. "
            f"The block changes expected cost by {-f['gain']:+,.2f} dollars."
        )
    elif role == "auditor":
        text = (
            f"The published advance for {state} is {data['advance']:,}. "
            f"The modeled net transfer is {data['net']:+,.1f} records. "
            "I would check linked liable and residence counts for excess filings before trusting that transfer."
        )
    else:
        raise ValueError("use planner or auditor")
    return {
        "label": "Simulated interview · rule-based",
        "role": role,
        "text": text,
        "forecast_id": snapshot.id,
        "source": data["origin"]["url"],
    }


def analyze(origin, state, world=World()):
    panel = origin if isinstance(origin, Panel) else Panel(origin)
    snapshot = issue(panel, state, world)
    return {
        "id": snapshot.id,
        "checkpoint": snapshot.thaw(),
        "branches": replay(snapshot),
        "challenge": challenge(panel, state, world),
        "interviews": [interview(snapshot, r) for r in ("planner", "auditor")],
    }
