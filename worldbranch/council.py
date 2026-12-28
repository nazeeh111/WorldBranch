"""Simultaneous, risk-neutral capacity choices on a finite market.

A profile key has one bit per office in input order. A 1 buys the office's
whole block before any workload is known. Each office minimizes its weighted
private bill, including receipts for selling idle regular capacity. All choices
and comparisons use integer cents times scenario weights.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

from .engine import integer
from .market import MAXIMUM, clear, example, validate
from .world import bounded

SCHEMA = "worldbranch.council/1"
MAX_OFFICES = 8


@dataclass(frozen=True)
class _Bill:
    accounts: tuple[int, ...]
    reservation: int
    rush: int
    handling: int
    trades: tuple[int, ...]

    @property
    def cost(self):
        return self.reservation + self.rush + self.handling


def _settle(spec, offices, key, price, weight, connected):
    """A purchase offsets only the owner's excess load, never creating saleable slack."""
    blocks = [o["block"] if bit == "1" else 0 for o, bit in zip(offices, key, strict=True)]
    accounts = [quantity * price * weight for quantity in blocks]
    reservation = sum(accounts)
    trades = [0] * len(spec["links"])
    rush = 0
    for shock in spec["scenarios"]:
        # Reducing the excess before clearing keeps the seller's original spare
        # capacity and reuses the market's route priority and transfer prices.
        loads = [
            q - min(block, max(0, q - office["capacity"]))
            for q, block, office in zip(shock["load"], blocks, offices, strict=True)
        ]
        row = clear(spec, {**shock, "load": loads}, False, connected=connected)
        for i, amount in enumerate(row["accounts"]):
            accounts[i] += amount * shock["weight"]
            rush += row["rush"][i] * offices[i]["rush_cents"] * shock["weight"]
        for route, units in row["trades"]:
            trades[route] += units * shock["weight"]
    handling = sum(n * link["cost_cents"] for n, link in zip(trades, spec["links"], strict=True))
    bill = _Bill(tuple(accounts), reservation, rush, handling, tuple(trades))
    if sum(accounts) != bill.cost:
        raise ArithmeticError("reservation, handling and rush bills do not balance")
    return bill


def _trajectory(profiles, start):
    """Switch every office with a strictly profitable unilateral move at the current key."""
    seen = {}
    steps = []
    key = start
    while key not in seen:
        seen[key] = len(steps)
        row = profiles[key]
        steps.append({"key": key, "actors": row["actors"]})
        if row["nash"]:
            return {"trajectory": steps, "cycle_start": None}
        key = row["next_key"]
    return {"trajectory": steps, "cycle_start": seen[key]}


def _limit(price, units, saving):
    """Highest admissible price where waiting costs strictly more than buying.

    A change of one cent shifts the weighted saving by exactly 'units'. Subtract
    one numerator cent before floor division to exclude a break-even tie.
    """
    last = price + (saving - 1) // units
    return min(MAXIMUM, last) if last > 0 else None


def _prices(profiles, offices, weight, price):
    """Solve for the complete set of whole-cent prices, including exact ties.

    Every profile's bill is affine in price with slope equal to the weighted
    number of slots. Compare with every other profile for group optimality.
    For each office compare its bill with its one-bit neighbor for stability.
    """
    slopes = {
        key: weight * sum(o["block"] for o, bit in zip(offices, key) if bit == "1")
        for key in profiles
    }

    def feasible(constraints):
        lo, hi = 1, MAXIMUM
        for slope, delta in constraints:
            # delta + slope * (new_price - price) <= 0
            if slope > 0:
                hi = min(hi, price + (-delta) // slope)
            elif slope < 0:
                lo = max(lo, price - delta // slope)
            elif delta > 0:
                return None
            if lo > hi:
                return None
        return [lo, hi]

    for key, row in profiles.items():
        stable = feasible(
            (
                slopes[key] - slopes[a["alternative"]],
                a["weighted_cost_cents"]
                - profiles[a["alternative"]]["offices"][i]["weighted_cost_cents"],
            )
            for i, a in enumerate(row["offices"])
        )
        cheapest = feasible(
            (slopes[key] - slopes[k], row["weighted_cost_cents"] - r["weighted_cost_cents"])
            for k, r in profiles.items()
        )
        both = None
        if stable and cheapest:
            lo, hi = max(stable[0], cheapest[0]), min(stable[1], cheapest[1])
            if lo <= hi:
                both = [lo, hi]
        row["price_ranges"] = {"nash": stable, "cheapest": cheapest, "both": both}


def _world(spec, offices, price, weight, connected):
    n = len(offices)
    keys = [f"{i:0{n}b}" for i in range(1 << n)]
    bills = {k: _settle(spec, offices, k, price, weight, connected) for k in keys}
    baseline = bills[keys[0]]
    minimum = min(b.cost for b in bills.values())
    profiles = {}

    def mean(total):
        return total // weight if total % weight == 0 else total / weight

    for key, bill in bills.items():
        reserve = []
        participants = []
        actors = []
        response = list(key)
        coalition = 0
        for i, office in enumerate(offices):
            bought = key[i] == "1"
            flip = "0" if bought else "1"
            other = key[:i] + flip + key[i + 1 :]
            alternative = bills[other]
            own = bill.accounts[i]
            saving = own - alternative.accounts[i]
            system_saving = bill.cost - alternative.cost
            # A switch from reserve to wait reverses the sign of the buying gain.
            sign = -1 if bought else 1
            units = office["block"] * weight
            baseline_gain = baseline.accounts[i] - own
            if bought:
                reserve.append(office["id"])
                coalition += baseline_gain
            if saving > 0:
                actors.append(office["id"])
                response[i] = flip
            participants.append(
                {
                    "id": office["id"],
                    "reserve": bought,
                    "weighted_cost_cents": own,
                    "cost_cents": mean(own),
                    "baseline_gain_cents": mean(baseline_gain),
                    "alternative": other,
                    "alternative_cents": mean(alternative.accounts[i]),
                    "gain_cents": mean(saving),
                    "regret_cents": mean(max(0, saving)),
                    "externality_cents": mean(system_saving - saving),
                    "private_limit_cents": _limit(price, units, sign * saving),
                    "system_limit_cents": _limit(price, units, sign * system_saving),
                }
            )
        gain = baseline.cost - bill.cost
        profiles[key] = {
            "key": key,
            "reserve": reserve,
            "weighted_cost_cents": bill.cost,
            "cost_cents": mean(bill.cost),
            "loss_cents": mean(bill.cost - minimum),
            "gain_cents": mean(gain),
            "coalition_gain_cents": mean(coalition),
            "spillover_cents": mean(gain - coalition),
            "reservation_cents": mean(bill.reservation),
            "rush_cents": mean(bill.rush),
            "handling_cents": mean(bill.handling),
            "trade_units": [mean(units) for units in bill.trades],
            "offices": participants,
            "nash": not actors,
            "actors": actors,
            "next_key": "".join(response),
        }
    _prices(profiles, offices, weight, price)
    return {
        "baseline": keys[0],
        "profiles": list(profiles.values()),
        "nash": [key for key in keys if profiles[key]["nash"]],
        "cheapest": [key for key in keys if bills[key].cost == minimum],
        **_trajectory(profiles, keys[0]),
        "from_reserve": _trajectory(profiles, keys[-1]),
    }


def council(spec=None, *, block_ratio=0.15, price_cents=None, budget=40960):
    """Enumerate every reservation profile and replay the same shocks without trading.

    Every office replaces the market's single buyer and block with a block
    proportional to its own regular capacity. The supplied slot price is the
    default. Blocks round to the nearest slot, ties to even, with a minimum of
    one slot. A pure Nash profile has no strictly profitable unilateral switch.
    Money fields are weighted mean cents unless prefixed with 'weighted_', in
    which case they are exact numerators with denominator 'weight'.
    """
    checkpoint = validate(example() if spec is None else spec)
    state = checkpoint.thaw()
    n = len(state["agents"])
    if n > MAX_OFFICES:
        raise ValueError(f"the council supports at most {MAX_OFFICES} offices")
    ratio = bounded(block_ratio, "block_ratio", 0.01, 1)
    price = state["slot_cents"] if price_cents is None else price_cents
    integer(price, "price_cents", 1, MAXIMUM)
    count = len(state["scenarios"])
    calls = 2 * (1 << n) * count
    if integer(budget, "council budget", 1, 100000) < calls:
        raise ValueError(f"council requires {calls} branch evaluations")
    weight = sum(row["weight"] for row in state["scenarios"])
    fraction = Fraction(str(ratio))
    offices = [
        {
            **agent,
            "id": agent["name"],
            "block": max(1, round(agent["capacity"] * fraction)),
        }
        for agent in state["agents"]
    ]
    return {
        "schema": SCHEMA,
        "title": state["title"],
        "issued": state["issued"],
        "evidence": state["evidence"],
        "checkpoint": checkpoint.id,
        "block_ratio": ratio,
        "price_cents": price,
        "weight": weight,
        "scenarios": count,
        "calls": calls,
        "offices": offices,
        "routes": state["links"],
        "linked": _world(state, offices, price, weight, True),
        "disconnected": _world(state, offices, price, weight, False),
        "caveats": [
            "Hypothetical reservations and trades on the supplied workload scenarios.",
            "Offices choose before demand is known. Purchased slots cannot be lent.",
            "Both worlds use identical loads and weights. Only the trading routes change.",
            "A profile lists offices in input order. A 1 buys the whole block.",
            "Bills are weighted mean cents. A positive switch gain saves the office money.",
            "A positive externality saves the other offices money when this office switches.",
            "Coalition gains compare buyers with all waiting. Spillovers cover everyone else.",
            (
                "Price limits are the highest allowed whole cents per slot where buying beats "
                "waiting with other orders fixed. Null means no positive price qualifies."
            ),
            "Regret is the saving available by switching alone before demand is known.",
            "A Nash profile has no profitable solo switch. Cheapest minimizes the total bill.",
            "Each price range includes both endpoints and ties. Null means no price qualifies.",
            "Best responses are simultaneous. Ties keep the current choice.",
            "A path can cycle even when a pure equilibrium exists elsewhere.",
        ],
    }
