"""Deterministic, simulated interviews about a capacity market.

Only the buyer chooses. Each participant's answer describes its own account
and the sum of all accounts. No answers represent observations or testimony.
"""

from __future__ import annotations

from .market import MAXIMUM, clear, simulate

QUESTIONS = {
    "act": "Why act?",
    "pay": "Who pays?",
    "failure": "What changes if a link fails?",
    "test": "How would I test this?",
}


def _money(cents):
    # A weighted mean may be less than a cent. Preserve a strict preference.
    if 0 < abs(cents) < 1:
        return "less than $0.01"
    return f"${abs(cents) / 100:,.2f}"


def _slots(count):
    return f"{count:,} slot{'s' if count != 1 else ''}"


def _advantage(gain):
    if gain == 0:
        return "both choices cost the same"
    return f"{'reserving' if gain > 0 else 'waiting'} saves {_money(gain)}"


def _account(cents):
    if cents == 0:
        return "breaks even"
    return f"{'pays' if cents > 0 else 'receives'} {_money(cents)} net"


def _change(delta):
    if delta == 0:
        return "stays the same"
    return f"{'rises' if delta > 0 else 'falls'} by {_money(delta)}"


def _price_test(spec, pairs):
    """Test the nearest whole-cent switch without rounding the break-even price.

    Price changes only the buyer's block fee in the reserve branch. Calculate
    the new weighted differences in integer cents before taking either mean.
    """
    weight = sum(w["weight"] for w, _ in pairs)
    slots = spec["block"] * weight
    price = spec["slot_cents"]

    def margin(key):
        return sum(w["weight"] * (w[key] - r[key]) for w, r in pairs)

    buyer = margin("buyer")
    # Ties go to waiting. If even one cent is too high, test the price floor.
    first_wait = price - (-buyer // slots)
    target = first_wait if buyer > 0 else first_wait - 1
    target = min(MAXIMUM, max(1, target))
    if target == price:
        target = 2 if price == 1 else price - 1
    extra = (target - price) * slots
    choice = "reserve" if buyer > extra else "wait"
    group = (margin("system") - extra) / weight
    limit = ""
    if not 1 < first_wait <= MAXIMUM:
        limit = "No allowed price changes the buyer's choice. "
    return target, (
        f"{limit}Set the price to {_money(target)} per slot and replay the same loads and weights. "
        f"The model should select {choice} for {spec['buyer']}. "
        f"Across all accounts, {_advantage(group)} on average."
    )


def _check_load(spec, i, load, wait, reserve):
    """Give a check against the participant's dispatch records for this row."""
    agent = spec["agents"][i]
    name = agent["name"]
    buyer = spec["buyer"]
    for role, verb in (("seller", "sells"), ("customer", "buys")):
        a, b = (
            sum(n for k, n in row["trades"] if spec["links"][k][role] == name)
            for row in (wait, reserve)
        )
        if a or b:
            break
    else:
        verb = "rushes"
        a, b = wait["rush"][i], reserve["rush"][i]
    return (
        f"Check {name}'s dispatch records against the assumed load of {load:,} and regular "
        f"capacity of {_slots(agent['capacity'])}. In the model, {name} {verb} "
        f"{_slots(a)} if {buyer} waits and {_slots(b)} if {buyer} reserves."
    )


def _failure(spec, result, index, scenarios, used, replays):
    """Use a recorded single-link result and replay one row at a fixed action.

    The market's cut table gives only the buyer's aggregate. Never attribute
    that number to the selected participant or to the whole network.
    """
    links = spec["links"]
    linked = result["worlds"]["linked"]
    buyer = spec["buyer"]
    name = spec["agents"][index]["name"]
    active = [c for c in result["cuts"] if links[c["link"]]["units"]]
    if not active:
        return {
            "personal": f"{name} has no active route to lose. No slots can trade.",
            "joint": (
                f"With every route disabled, {_advantage(linked['system']['gain'])} on average "
                f"across all accounts. The model selects {linked['buyer']['action']} for {buyer}."
            ),
            "refs": ["linked and alone means", "no active links"],
        }

    def relevance(cut):
        route = links[cut["link"]]
        direct = name in (route["seller"], route["customer"])
        return direct, abs(cut["gain"] - linked["buyer"]["gain"]), cut["link"] in used

    cut = max(active, key=relevance)
    k = cut["link"]
    link = links[k]
    route = f"{link['seller']} → {link['customer']}"
    if k not in used:
        # Deleting a route that always cleared zero cannot affect later sales.
        return {
            "personal": (
                f"{route} carries no slots in any scenario under either choice. "
                f"Removing it leaves {name}'s account unchanged."
            ),
            "joint": (
                f"Total cost stays the same for each choice. "
                f"The model still selects {cut['action']} for {buyer}."
            ),
            "link": k,
            "refs": ["linked_wait and linked_reserve trades", f"cuts[{k}]"],
        }
    if k not in replays:
        # Peak simulated use, then waiting and the first ID in lexical order.
        branches = result["trace"]["branches"]
        units, reserve, sid, before = min(
            (-dict(row["trades"]).get(k, 0), buy, row["id"], row)
            for buy, branch in ((False, "linked_wait"), (True, "linked_reserve"))
            for row in branches[branch]
        )
        after = clear(spec, scenarios[sid], reserve, exclude=k)
        replays[k] = -units, reserve, before, after
    units, reserve, before, after = replays[k]
    personal = after["accounts"][index] - before["accounts"][index]
    joint = after["system"] - before["system"]
    action = "reserve" if reserve else "wait"
    return {
        "personal": (
            f"If {buyer} {action}s, {route} carries {_slots(units)} in this scenario. "
            f"Without that route, {name}'s net cost {_change(personal)}."
        ),
        "joint": (
            f"On the same workload, total cost {_change(joint)}. "
            f"Across all workloads without this route, {_advantage(cut['gain'])} on average "
            f"for {buyer}. The buyer's choice {'switches to' if cut['flips'] else 'stays at'} "
            f"{cut['action']}."
        ),
        "scenario": before["id"],
        "branch": f"linked_{action}",
        "link": k,
        "refs": [
            f"linked_{action} · {before['id']}",
            f"peak use replay without links[{k}]",
            f"cuts[{k}]",
        ],
    }


def briefing(spec):
    """Return a compact, local JSON pack for every participant and question."""
    result = simulate(spec)
    trace = result["trace"]
    linked = result["worlds"]["linked"]
    buyer = spec["buyer"]
    branches = trace["branches"]
    pairs = list(zip(branches["linked_wait"], branches["linked_reserve"], strict=True))
    used = {k for pair in pairs for row in pair for k, _ in row["trades"]}
    scenarios = {row["id"]: row for row in spec["scenarios"]}
    fee = _money(spec["block"] * spec["slot_cents"])
    target, test = _price_test(spec, pairs)
    mean_ref = f"linked_wait and linked_reserve · {len(pairs)} weighted scenario"
    if len(pairs) != 1:
        mean_ref += "s"
    policy = (
        f"{buyer}'s costs tie, so the model selects wait."
        if linked["buyer"]["gain"] == 0
        else f"The model follows {buyer}'s costs and selects {linked['buyer']['action']}."
    )
    replays = {}
    participants = []
    for i, agent in enumerate(spec["agents"]):
        name = agent["name"]
        # Illustrate this account's largest absolute change. All averages
        # still use every scenario, including rows with no change.
        wait, reserve = min(
            pairs,
            key=lambda p: (-abs(p[0]["accounts"][i] - p[1]["accounts"][i]), p[0]["id"]),
        )
        sid = wait["id"]
        load = scenarios[sid]["load"][i]
        row_ref = f"linked_wait and linked_reserve · {sid}"
        answers = {
            "act": {
                "personal": (
                    f"For {name}, {_advantage(linked['agents'][i])} on average. "
                    f"Only {buyer} decides whether to reserve {_slots(spec['block'])}."
                ),
                "joint": (
                    f"Across all accounts, {_advantage(linked['system']['gain'])} on average. "
                    f"{policy}"
                ),
                "refs": [mean_ref],
            },
            "pay": {
                "personal": (
                    f"If {buyer} waits, {name} {_account(wait['accounts'][i])}. "
                    f"If {buyer} reserves, {name} {_account(reserve['accounts'][i])}."
                ),
                "joint": (
                    f"Only {buyer} pays the {fee} reservation fee. Transfers cancel across "
                    f"accounts. Total cost is {_money(wait['system'])} for waiting and "
                    f"{_money(reserve['system'])} for reserving, including the fee."
                ),
                "scenario": sid,
                "refs": [row_ref, f"largest absolute change for {name}"],
            },
            "failure": _failure(spec, result, i, scenarios, used, replays),
            "test": {
                "personal": _check_load(spec, i, load, wait, reserve),
                "joint": test,
                "scenario": sid,
                "slot_cents": target,
                "refs": [row_ref, "price test from weighted buyer and system costs"],
            },
        }
        for answer in answers.values():
            answer["refs"].insert(0, f"trace {trace['id'][:12]}")
        participants.append({"id": name, "name": name, "answers": answers})
    return {
        "simulated": True,
        "label": "SIMULATED",
        "note": "Conditional account calculations only. No participant was interviewed.",
        "trace_id": trace["id"],
        "checkpoint": trace["checkpoint"],
        "buyer": buyer,
        "market_calls": result["calls"],
        "replay_calls": len(replays),
        "questions": [{"id": k, "label": v} for k, v in QUESTIONS.items()],
        "participants": participants,
    }


def interview(spec, participant, question):
    """Select one simulated answer by exact agent name and enumerated question ID."""
    if not isinstance(question, str) or question not in QUESTIONS:
        raise ValueError("choose a question from " + ", ".join(QUESTIONS))
    pack = briefing(spec)
    participants = pack.pop("participants")
    del pack["questions"]
    for row in participants:
        if row["id"] == participant:
            return {
                **pack,
                "participant": participant,
                "question": question,
                "prompt": QUESTIONS[question],
                **row["answers"][question],
            }
    raise ValueError("choose a participant from the market agents")
