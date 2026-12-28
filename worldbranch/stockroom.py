"""Five days of hypothetical meal-kit orders with a decision after day two."""

from itertools import product

from .engine import digest, integer
from .simulation import Simulation

SCHEMA = "worldbranch.stockroom/1"
DEFAULTS = {
    "seed": 17,
    "trial": 0,
    "limit": 6,
    "delay_percent": 50,
    "bay_rush_cents": 1000,
    "hill_rush_cents": 1200,
    "dispatch_cents": 600,
    "per_kit_cents": 100,
    "transfer_cents": 300,
}

# Inclusive ranges, one pair per day. Bay's surge precedes Hill's.
ORDERS = {
    "Bay": [(2, 3), (2, 3), (6, 9), (2, 3), (2, 3)],
    "Hill": [(2, 3), (2, 3), (1, 2), (9, 11), (2, 3)],
}
ACTIONS = {
    "keep": {"reroute": False, "hill_day": 4},
    "reroute": {"reroute": True, "hill_day": 4},
    "late_keep": {"reroute": False, "hill_day": 5},
    "late_reroute": {"reroute": True, "hill_day": 5},
}


def opening():
    return {
        "depot": 24,
        "stock": {"Bay": 6, "Hill": 14},
        "truck": {"Bay": 0, "Hill": 0},
        "account_cents": {"Bay": 0, "Hill": 0},
    }


def step(state, action, clock):
    """Draw the same store orders under every policy."""
    orders = {}
    for store, ranges in ORDERS.items():
        low, high = ranges[clock.tick - 1]
        orders[store] = low + clock.index(high - low + 1, store, "orders")
    return serve(state, action, clock.tick, orders)


def serve(state, action, day, orders):
    """Receive trucks, fill local orders, share spare kits, then buy any shortfall."""
    stock, truck = state["stock"], state["truck"]
    rush, arrivals = {}, {}
    for store in stock:
        due = 4 if store == "Bay" else action["hill_day"]
        arrivals[store] = truck[store] if day == due else 0
        truck[store] -= arrivals[store]
        stock[store] += arrivals[store]

        local = min(orders[store], stock[store])
        stock[store] -= local
        rush[store] = orders[store] - local

    terms = DEFAULTS | action
    moved = 0
    if day == 3 and action["reroute"]:
        moved = min(terms["limit"], stock["Hill"], rush["Bay"])
        stock["Hill"] -= moved
        rush["Bay"] -= moved

    # Bay pays Hill for the kits. Only the courier and rush purchases cost the network.
    payment = terms["transfer_cents"] * moved
    courier = terms["dispatch_cents"] + terms["per_kit_cents"] * moved if moved else 0
    accounts = state["account_cents"]
    accounts["Bay"] += terms["bay_rush_cents"] * rush["Bay"] + payment + courier
    accounts["Hill"] += terms["hill_rush_cents"] * rush["Hill"] - payment

    if day == 3:
        for store, kits in (("Bay", 8), ("Hill", 16)):
            state["depot"] -= kits
            truck[store] += kits

    return {
        "orders": orders,
        "arrivals": arrivals,
        "moved": moved,
        "rush": rush,
        "stock": stock.copy(),
        "truck": truck.copy(),
        "depot": state["depot"],
        "account_cents": accounts.copy(),
    }


def _trace(seed, trial, actions):
    sim = Simulation(step, model="stockroom/v1")
    root = sim.start(opening(), seed=seed, trial=trial)
    prefix = sim.run(root, ACTIONS["keep"], steps=2)
    split = sim.fork(prefix.checkpoint, actions, steps=3, baseline="keep")
    return prefix, split


def experiment(seed=17, trial=0):
    """Return the shared prefix and four matched continuations at the example prices."""
    return _trace(seed, trial, ACTIONS)


def _remaining_orders(tick):
    """Every store and day varies independently and uniformly inside its range."""
    days = []
    for bands in list(zip(*ORDERS.values(), strict=True))[tick:]:
        quantities = product(*(range(low, high + 1) for low, high in bands))
        days.append([dict(zip(ORDERS, row, strict=True)) for row in quantities])
    return product(*days)


def _ratio(total, weight):
    # Keep whole numbers as integers so a browser JSON round trip preserves the digest.
    return total // weight if total % weight == 0 else total / weight


def _comparison(keep, reroute, weight):
    # Decide in integer cents before dividing to display a mean.
    return {
        "keep_cents": _ratio(keep, weight),
        "reroute_cents": _ratio(reroute, weight),
        "gain_cents": _ratio(keep - reroute, weight),
        "decision": "reroute" if keep > reroute else "keep",
    }


def _value(prefix, actions, params):
    """Price every continuation of this checkpoint, independently of the sampled suffix."""
    frame = prefix.checkpoint.thaw()
    tick, initial = frame["tick"], frame["state"]
    costs = dict.fromkeys(actions, 0)
    dispatches = dict.fromkeys(actions, 0)
    paths = 0
    for path in _remaining_orders(tick):
        paths += 1
        for name, action in actions.items():
            # Copy the three mutable ledgers without decoding the same checkpoint again.
            state = {
                "depot": initial["depot"],
                "stock": initial["stock"].copy(),
                "truck": initial["truck"].copy(),
                "account_cents": initial["account_cents"].copy(),
            }
            for day, orders in enumerate(path, tick + 1):
                row = serve(state, action, day, orders)
                dispatches[name] += int(row["moved"] > 0)
            costs[name] += sum(state["account_cents"].values())

    delay = params["delay_percent"]

    def weighted(values, policy):
        return (100 - delay) * values[policy] + delay * values["late_" + policy]

    keep, reroute = weighted(costs, "keep"), weighted(costs, "reroute")
    timely = costs["keep"] - costs["reroute"]
    late = costs["late_keep"] - costs["late_reroute"]
    cutoff = _ratio(100 * timely, timely - late) if timely != late else None
    trips = weighted(dispatches, "reroute")
    fee = keep - reroute + params["dispatch_cents"] * trips
    return {
        **_comparison(keep, reroute, paths * 100),
        "paths": paths,
        "on_time": _comparison(costs["keep"], costs["reroute"], paths),
        "late": _comparison(costs["late_keep"], costs["late_reroute"], paths),
        "reversal": (timely > 0) != (late > 0),
        "break_even_percent": cutoff if cutoff is not None and 0 <= cutoff <= 100 else None,
        "dispatch_break_even_cents": _ratio(fee, trips) if trips and fee >= 0 else None,
    }


def plan(**params):
    """Return a portable matched trace and conditional costs for the day-three choice.

    Seed and trial select the shared order history and illustrative future orders.
    The independent probability of Hill's delayed delivery affects valuation only.
    Shipment limits and prices take effect after the checkpoint.
    """
    if params.keys() - DEFAULTS.keys():
        raise ValueError("unknown stockroom parameter")
    params = DEFAULTS | params
    bounds = {"seed": 2**32 - 1, "trial": 2**32 - 1, "limit": 6, "delay_percent": 100}
    for name, value in params.items():
        integer(value, name, 0, bounds.get(name, 1_000_000))

    edits = {
        name: value
        for name, value in params.items()
        if name not in ("seed", "trial", "delay_percent") and value != DEFAULTS[name]
    }
    actions = {name: policy | edits for name, policy in ACTIONS.items()}
    prefix, split = _trace(params["seed"], params["trial"], actions)
    result = {
        "schema": SCHEMA,
        "params": params,
        "order_ranges": {store: list(map(list, ranges)) for store, ranges in ORDERS.items()},
        "checkpoint": {"id": prefix.id, **prefix.checkpoint.thaw()},
        "prefix": list(prefix.events),
        "branches": {
            name: {
                "id": run.id,
                "action": actions[name],
                **ACTIONS[name],
                "events": list(run.events),
                "cost_cents": sum(run.state["account_cents"].values()),
            }
            for name, run in split.branches.items()
        },
        "first_divergence": split.first_divergence,
        "calls": prefix.calls + split.calls,
        "saved_calls": split.saved_calls,
        "value": _value(prefix, actions, params),
    }
    return {"id": digest(result), **result}


def presets():
    """Build the offline examples in display order, beginning with the base case."""
    return [
        plan(),
        plan(delay_percent=80),
        plan(limit=0),
        plan(hill_rush_cents=600),
        plan(trial=1),
    ]
