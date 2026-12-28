"""Five days of hypothetical meal-kit orders. Run with python3 -m examples.stockroom."""

from fractions import Fraction

from worldbranch.stockroom import ACTIONS, ORDERS, experiment, opening, plan, serve, step

__all__ = ["ACTIONS", "ORDERS", "experiment", "opening", "report", "serve", "step"]


def report(prefix, split):
    """Print a matched trace returned by experiment()."""
    if split.checkpoint != prefix.checkpoint:
        raise ValueError("branches must start from the supplied checkpoint")
    events = {name: run.events for name, run in split.branches.items()}
    _trace(prefix.state["stock"], prefix.events, events)


def _trace(stock, prefix, branches):
    def orders(events):
        return [e["observation"]["orders"] for e in events]

    paired = orders(branches["keep"])
    if any(orders(events) != paired for events in branches.values()):
        raise ValueError("cannot compare paths with different orders")
    trace = orders(prefix) + paired
    print("Hypothetical meal kits. Daily orders at Bay/Hill, shared by all paths")
    print("  ".join(f"day {i} {o['Bay']}/{o['Hill']}" for i, o in enumerate(trace, 1)))
    print(f"After day 2, Bay holds {stock['Bay']} kits and Hill holds {stock['Hill']}.")
    print("Hill delivery  Day 3 policy  Kits sent  Day 4 Hill rush  Five-day cost")
    costs = {}
    for name, action in ACTIONS.items():
        day3, day4, day5 = (e["observation"] for e in branches[name])
        costs[name] = sum(day5["account_cents"].values())
        due = action["hill_day"]
        policy = "reroute" if action["reroute"] else "keep"
        cost = f"${costs[name] / 100:.2f}"
        print(
            f"day {due:<10} {policy:<13} {day3['moved']:>9} {day4['rush']['Hill']:>16} {cost:>13}"
        )

    on_time = costs["keep"] - costs["reroute"]
    late = costs["late_keep"] - costs["late_reroute"]
    if on_time > 0 > late:
        print(f"Rerouting saves ${on_time / 100:.2f} if Hill's truck arrives on time.")
        print(f"A one-day delay makes rerouting ${-late / 100:.2f} more expensive.")
        threshold = Fraction(on_time, on_time - late)
        print(
            f"For these orders, the two policies tie at a late delivery probability of {threshold}."
        )
        print("Check Hill's receiving scan against the start of day 4 orders.")


if __name__ == "__main__":
    case = plan()
    events = {name: branch["events"] for name, branch in case["branches"].items()}
    _trace(case["checkpoint"]["state"]["stock"], case["prefix"], events)
    value = case["value"]
    print()
    print(f"Day 2 decision across {value['paths']} possible order sequences")
    print(f"Assumed chance of delay {case['params']['delay_percent']}%")
    print(f"Expected cost to keep stock  ${value['keep_cents'] / 100:.2f}")
    print(f"Expected cost to reroute     ${value['reroute_cents'] / 100:.2f}")
    if value["gain_cents"] == 0:
        print("The costs tie. Keep stock at Hill.")
    else:
        choice = "Rerouting" if value["decision"] == "reroute" else "Keeping stock"
        print(f"{choice} saves ${abs(value['gain_cents']) / 100:.2f} in expectation.")
