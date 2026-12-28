"""Exploratory allocation of simulated second opinions on frozen, text-matched cases.

Choose offices from published prefixes before loading the scores or the replies.
These are counterfactual budgets over saved runs. No new model is called.
"""

import argparse
import csv
import json
from collections import Counter
from itertools import combinations
from math import fsum
from pathlib import Path
from statistics import fmean

from worldbranch import Panel, World, as_of
from worldbranch.world import position

from .voices import CAP, PROMPT_BYTES, STUDY, questions

PAIRS = tuple(combinations(STUDY, 2))
ARMS = ("direct", "padded", "miro")
POLICIES = ("interaction", "margin", "rotation", "random", "one", "all")


def schedule():
    choices = {}
    indexes = {}
    for case in questions():
        day = case["release"]
        if day in choices:
            continue
        p = Panel(as_of(day))
        if case["panel"] != p.id:
            raise ValueError("changed prefix")
        shifts = [p.move(w) for w in (World(), World(graph="acs15"), World(strength=0.5))]
        scores = {}
        margin = {}
        for state in STUDY:
            c = p.contract(state)
            i = position(state)
            gains = [fmean(c.gain(x + v[i]) for x in p.local[i]) for v in shifts]
            g = fmean(gains)
            ev = fmean(max(0.0, z) for z in gains) - max(0.0, g)
            scores[state] = (round(ev, 7), (max(gains) - min(gains)) / (0.01 + abs(g)))
            margin[state] = abs(g) / c.block
        turn = 2 * len(choices) % len(STUDY)
        choices[day] = {
            "interaction": sorted(STUDY, key=scores.get, reverse=True)[:2],
            "margin": sorted(STUDY, key=margin.get)[:2],
            "rotation": list(STUDY[turn : turn + 2]),
        }
        indexes[day] = {"scores": scores, "margin": margin, "panel": p.id}
    if len(choices) != 6:
        raise ValueError("expected six dates")
    return choices, indexes


def random_distribution(increments, logs, arm):
    # Convolve exact distributions over the 28 pairs each date. The first
    # coordinate counts half-claims. The others track realized token totals.
    dist = Counter({(0, 0, 0): 1})
    for day, changes in increments.items():
        updates = Counter()
        for i, j in PAIRS:
            x, y = logs[day, i][arm][1], logs[day, j][arm][1]
            stats = (
                round(2 * (changes[i] + changes[j])),
                x["input_tokens"] + y["input_tokens"],
                x["decode_steps"] + y["decode_steps"],
            )
            updates[stats] += 1
        new = Counter()
        for (d, t, u), count in dist.items():
            for (change, more, steps), n in updates.items():
                new[d + change, t + more, u + steps] += count * n
        dist = new
    if sum(dist.values()) != len(PAIRS) ** len(increments):
        raise ArithmeticError("missing allocations")
    return dist


def summarize_allocations(counts, plan, first, cells):
    # This is an after-the-fact diagnostic. A scheduler does not see how
    # many tokens the second model would have produced before selecting it.
    matched = Counter()
    target = tuple(plan[k] - first[k] for k in ("input_tokens", "decode_steps"))
    for (delta, t, u), count in counts.items():
        if (t, u) == target:
            matched[delta] += count
    n = sum(matched.values())
    at = round((plan["absolute"] - first["absolute"]) * 2 * cells)
    if not matched[at]:
        raise ArithmeticError("interaction allocation missing from matched schedules")
    return {
        "n": n,
        "mae": first["absolute"] + sum(v * k for k, v in matched.items()) / (2 * cells * n),
        "strictly_lower_mae": sum(v for k, v in matched.items() if k < at) / n,
        "tied_mae": matched[at] / n,
    }


def weight(policy, day_picks, state):
    if policy == "one":
        return 0
    if policy == "all":
        return 1
    if policy == "random":
        return 2 / len(STUDY)
    return int(state in day_picks[policy])


def run(root=Path("results")):
    chosen, index = schedule()
    metrics = ("absolute", "brier", "regret", "covered")
    usage = ("input_tokens", "decode_steps", "seconds")
    outcomes = {}
    with (root / "matched.csv").open() as f:
        for r in csv.DictReader(f):
            key = (r["day"], r["state"], r["method"])
            if key in outcomes:
                raise ValueError("duplicate comparison")
            outcomes[key] = r
    raw = (root / "interviews.jsonl").read_text().splitlines()
    masks = (root / "padding.jsonl").read_text().splitlines()
    logs = {}
    for record, masked in zip(raw, masks, strict=True):
        r = json.loads(record)
        key = r["release"], r["state"]
        if key in logs or index[key[0]]["panel"] != r["panel"]:
            raise ValueError("changed calls")
        if r["direct"][0]["answer"] != r["miro"][0]["answer"]:
            raise ValueError("first calls differ")
        logs[key] = {
            "direct": r["direct"],
            "miro": r["miro"],
            "padded": [r["direct"][0], json.loads(masked)],
        }
        for metric in ("decode_steps", "input_tokens"):
            if any(u[metric] != v[metric] for u, v in zip(logs[key]["miro"], logs[key]["padded"])):
                raise ValueError("padded and peer spends differ")
    if len(logs) != 48:
        raise ValueError("wrong number of cases")

    arms = {}
    for arm in ARMS:
        policies = {}
        changes = {}
        for day in chosen:
            changes[day] = {}
            for office in STUDY:
                delta = float(outcomes[day, office, arm]["absolute"]) - float(
                    outcomes[day, office, "first"]["absolute"]
                )
                if 2 * delta != round(2 * delta):
                    raise ValueError("off the half-claim grid")
                changes[day][office] = delta
        counts = random_distribution(changes, logs, arm)
        dist = Counter()
        for (delta, _, _), count in counts.items():
            dist[delta] += count
        for policy in POLICIES:
            sums = {k: [] for k in (*metrics, *usage, "calls", "changed_actions", "changed_counts")}
            for day, picks in chosen.items():
                for state in STUDY:
                    w = weight(policy, picks, state)
                    first, extra = logs[day, state][arm]
                    base = outcomes[day, state, "first"]
                    pair = outcomes[day, state, arm]
                    if base["actual"] != pair["actual"]:
                        raise ValueError("unpaired scores")
                    for k in metrics:
                        sums[k].append((1 - w) * float(base[k]) + w * float(pair[k]))
                    for k in usage:
                        sums[k].append(first[k] + w * extra[k])
                    sums["calls"].append(1 + w)
                    sums["changed_actions"].append(w * (base["reserve"] != pair["reserve"]))
                    sums["changed_counts"].append(w * (base["median"] != pair["median"]))
            row = {k: fmean(v) if k in metrics else fsum(v) for k, v in sums.items()}
            if policy not in ("one", "all") and row["calls"] != 60:
                raise ArithmeticError("unequal call budget")
            if policy in ("interaction", "rotation", "margin"):
                loss = round(2 * sum(changes[d][s] for d, p in chosen.items() for s in p[policy]))
                row["fraction_random_strictly_lower_mae"] = sum(
                    n for v, n in dist.items() if v < loss
                ) / sum(dist.values())
                row["fraction_random_tied_mae"] = dist.get(loss, 0) / sum(dist.values())
            policies[policy] = row
        direct = policies["one"]["absolute"] + sum(k * v for k, v in dist.items()) / (
            2 * len(logs) * sum(dist.values())
        )
        if abs(direct - policies["random"]["absolute"]) > 1e-9:
            raise ArithmeticError("random expectation disagrees with exact distribution")
        arms[arm] = {
            "policies": policies,
            "matched_to_interaction": summarize_allocations(
                counts, policies["interaction"], policies["one"], len(logs)
            ),
            "random_total_half_claim_delta": dict(sorted(dist.items())),
        }
    return {
        "label": "Retrospective replay of saved simulated reviewers. No hidden reasoning measured.",
        "days": len(chosen),
        "states": list(STUDY),
        "cases": len(logs),
        "selected_per_date": 2,
        "numeric_gain_evaluations_per_date": 3 * 26 * len(STUDY),
        "random_schedules": len(PAIRS) ** len(chosen),
        "max_prompt_bytes": PROMPT_BYTES,
        "max_output_tokens": CAP,
        "selections": chosen,
        "prefix_scores": index,
        "arms": arms,
    }


def write(out, root=Path("results")):
    result = run(root)
    with Path(out).open("x") as f:
        json.dump(result, f, indent=2, sort_keys=True)
        f.write("\n")
    for name, arm in result["arms"].items():
        for policy, r in arm["policies"].items():
            print(
                name,
                policy,
                *[
                    round(r[k], 6)
                    for k in (
                        "calls",
                        "input_tokens",
                        "decode_steps",
                        "absolute",
                        "brier",
                        "regret",
                        "changed_actions",
                    )
                ],
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    write(parser.parse_args().out)
