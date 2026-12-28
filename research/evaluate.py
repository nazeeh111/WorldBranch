"""Prequential workload and allocation study. No external services. Run from the repository root."""

from __future__ import annotations

import argparse
import csv
import json
import time
from bisect import bisect
from collections import defaultdict
from datetime import date
from itertools import accumulate
from math import fsum
from pathlib import Path
from random import Random
from statistics import fmean

from worldbranch import History, Panel, World, releases
from worldbranch.archive import WEEK
from worldbranch.engine import digest, quantile
from worldbranch.geo import STATES
from worldbranch.world import N, routing

SEED = 1701
REPEATS = 32
STRATEGIES = (
    "interaction",
    "range",
    "information",
    "fixed",
    "equal",
    "margin",
    "random",
    "pilot",
    "full",
)
NAMES = (
    "network",
    "local",
    "agents",
    "raw_exact",
    "excess_agents",
    "history",
    "older",
    "half",
    "shuffle",
    "unclipped",
)
ZERO = (0.0,) * N


def agents(panel, seed, *, excess=False):
    """Systematic PPS sampling. A cohort is an equally weighted group of claims."""
    rng = Random(seed)
    weights = [list(accumulate(p)) for p in routing()]
    for row in weights:
        row[-1] = 1.0
    results = [[] for _ in STATES]
    population = (
        panel.excess if excess else tuple(n or m for n, m in zip(panel.advance, panel.levels))
    )
    for t in range(len(panel.local[0])):
        y = [panel.local[i][t] - population[i] for i in range(N)] if excess else [0.0] * N
        total = fsum(y) + fsum(population)
        for i, (n, probs) in enumerate(zip(population, weights)):
            size = min(128, max(1, int(n))) if n > 0 else 0
            if not size:
                continue
            offset = rng.random()
            mass = n / size
            for k in range(size):
                y[bisect(probs, (k + offset) / size)] += mass
        if abs(fsum(y) - total) > 1e-6:
            raise ArithmeticError("routing lost workload")
        for col, x in zip(results, y):
            col.append(x)
    return results


def judge(c, forecast, y):
    act = forecast["action"] == "reserve"
    event = int(y >= c.cutoff)
    return {
        "probability": forecast["probability"],
        "event": event,
        "median": forecast["median"],
        "actual": y,
        "absolute": abs(forecast["median"] - y),
        "error": forecast["median"] - y,
        "brier": (forecast["probability"] - event) ** 2,
        "covered": int(forecast["lo"] <= y <= forecast["hi"]),
        "width": forecast["hi"] - forecast["lo"],
        "reserve": int(act),
        "gain": forecast["gain"],
        "cost": c.cost(y, act),
        "regret": max(0.0, c.gain(y)) - (c.gain(y) if act else 0.0),
        "saving": c.gain(y) if act else 0.0,
    }


def allocate(cube, contracts, release, *, audit=None):
    """The cube is a cache for evaluation. Selection may see only pilot indices.

    The costly operation counted is integrating one more historical shock in
    three worlds. Build the cube once to compare algorithms on identical inputs.
    """
    width = len(cube[0][0])
    if width != 26 or len(cube) != N:
        raise ValueError("needs the full panel")
    full = [fmean(x for world in row for x in world) for row in cube]
    actions = {key: [0] * N for key in STRATEGIES}
    ranks = {k: [0] * N for k in STRATEGIES}
    for rep in range(REPEATS):
        random = Random(SEED + release.toordinal() * REPEATS + rep)
        order = random.sample(range(width), width)
        pilot = []
        score = []
        for i, cell in enumerate(cube):
            gains = [(arr[order[0]] + arr[order[1]]) / 2 for arr in cell]
            avg = fmean(gains)
            pilot.append(avg)
            evpi = fmean(max(0.0, g) for g in gains) - max(0.0, avg)
            score.append((round(evpi, 7), (max(gains) - min(gains)) / (0.01 + abs(avg))))
        rotate = (release.toordinal() // 7 * 6) % N
        m = 6
        effort = m * (width - 2)
        even, rem = divmod(effort, N)
        fixed = [(rotate + j) % N for j in range(N)]
        selections = {
            "fixed": set(fixed[:m]),
            "random": set(random.sample(range(N), m)),
            "interaction": set(sorted(range(N), key=score.__getitem__, reverse=True)[:m]),
            "range": set(sorted(range(N), key=lambda i: score[i][1], reverse=True)[:m]),
            "information": set(sorted(range(N), key=lambda i: score[i][0], reverse=True)[:m]),
            "margin": set(sorted(range(N), key=lambda i: abs(pilot[i]) / contracts[i].block)[:m]),
        }
        if audit is not None:
            audit["runs"] += 1
            audit["picks"] += m
            audit["overlap"] += len(selections["interaction"] & selections["range"])
            audit["identical"] += int(selections["interaction"] == selections["range"])
            audit["positive"] += sum(score[i][0] > 0 for i in selections["interaction"])
        for key in STRATEGIES:
            total = 0
            for i, cell in enumerate(cube):
                if key == "pilot":
                    n = 2
                elif key == "full":
                    n = width
                elif key == "equal":
                    n = 2 + even + int((i - rotate) % N < rem)
                else:
                    n = width if i in selections[key] else 2
                total += n - 2
                ranks[key][i] += n * 3
                if n == width:
                    est = full[i]
                elif n == 2:
                    est = pilot[i]
                else:
                    est = fmean(arr[j] for arr in cell for j in order[:n])
                actions[key][i] += int(est > 1e-9)
            if key not in ("pilot", "full") and total != effort:
                raise ArithmeticError("unequal evaluation budgets")
    return {
        key: [(x / REPEATS, f, r / REPEATS) for x, f, r in zip(actions[key], full, ranks[key])]
        for key in STRATEGIES
    }


def predict(p, clock):
    """Inputs contain no future release. Every estimate is materialized now."""
    day = p.origin.current.released
    contracts = [p.contract(s) for s in STATES]
    preds = {}
    loads = {}

    for name in NAMES:
        start = time.process_time()
        if name == "agents":
            sample = agents(p, SEED + day.toordinal())
        elif name == "raw_exact":
            pop = [a or b for a, b in zip(p.advance, p.levels)]
            sample = [[fsum(row[j] * n for row, n in zip(routing(), pop))] * 26 for j in range(N)]
        elif name == "excess_agents":
            sample = agents(p, SEED + day.toordinal(), excess=True)
        elif name == "history":
            sample = p.history
        else:
            other = Panel(p.origin, clip=False) if name == "unclipped" else p
            world = {
                "older": World(graph="acs15"),
                "half": World(strength=0.5),
                "shuffle": World(graph="shuffle"),
            }.get(name, World())
            delta = ZERO if name == "local" else other.move(world)

            sample = [
                [round(max(0.0, v + d), 9) for v in row] for row, d in zip(other.local, delta)
            ]
        loads[name] = sample
        preds[name] = [c.forecast(y) for c, y in zip(contracts, sample)]
        clock[name] += time.process_time() - start
    start = time.process_time()
    cube = [
        [[c.gain(x) for x in loads[k][i]] for k in ("network", "older", "half")]
        for i, c in enumerate(contracts)
    ]
    audit = defaultdict(int)
    allocation = allocate(cube, contracts, day, audit=audit)
    clock["allocation_all_strategies"] += time.process_time() - start
    sensitivity = {}
    for key, w in (
        ("capacity90", World(capacity_scale=0.90)),
        ("capacity110", World(capacity_scale=1.10)),
        ("price85", World(price_cents=682)),
        ("price115", World(price_cents=922)),
    ):
        cs = [p.contract(s, w) for s in STATES]
        sensitivity[key] = (
            cs,
            {
                m: [c.forecast(ys)["action"] for c, ys in zip(cs, loads[m])]
                for m in ("local", "network")
            },
        )
    permutations = []
    for seed in range(SEED, SEED + 20):
        shifts = p.move(World(graph="shuffle", seed=seed))
        permutations.append(
            [
                c.forecast([max(0.0, v + d) for v in row])
                for c, row, d in zip(contracts, p.local, shifts)
            ]
        )
    record = {"id": p.id, "day": day.isoformat(), "methods": preds, "allocation": allocation}
    return (p, contracts, preds, allocation, sensitivity, permutations, dict(audit), digest(record))


def measure(rows):
    n = len(rows)
    if not n:
        return {"n": 0}
    means = {
        k: fmean(r[k] for r in rows)
        for k in (
            "brier",
            "absolute",
            "error",
            "covered",
            "width",
            "cost",
            "regret",
            "saving",
            "reserve",
            "event",
            "probability",
        )
    }
    means["wape"] = sum(r["absolute"] for r in rows) / sum(r["actual"] for r in rows)
    ece = 0.0
    bins = []
    for b in range(5):
        group = [r for r in rows if min(4, int(r["probability"] * 5)) == b]
        item = {"bin": b, "n": len(group)}
        if group:
            item["p"] = fmean(x["probability"] for x in group)
            item["rate"] = fmean(x["event"] for x in group)
            ece += len(group) / n * abs(item["p"] - item["rate"])
        bins.append(item)
    return {"n": n, **means, "ece": ece, "bins": bins}


def interval(differences, width=4):
    """Resample entire non-overlapping blocks of weeks. No block spans a gap."""
    blocks = []
    last = None
    for day, vals in sorted(differences.items()):
        if last is None or (day - last).days not in (6, 7, 8) or len(blocks[-1]) >= width:
            blocks.append([])
        blocks[-1].append(fmean(vals))
        last = day
    rng = Random(SEED)
    totals = [(sum(g), len(g)) for g in blocks]
    boot = []
    for _ in range(2000):
        draws = rng.choices(totals, k=len(totals))
        boot.append(sum(x for x, n in draws) / sum(n for x, n in draws))
    return {
        "mean": fmean(x for g in blocks for x in g),
        "lower": quantile(boot, 0.025),
        "upper": quantile(boot, 0.975),
        "blocks": len(blocks),
    }


def write_csv(path, rows):
    with path.open("w", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: round(v, 10) if type(v) is float else v for k, v in row.items()})


def summary(rows, alloc, scenarios, shuffles, locks):
    main = {k: measure([r for r in rows if r["method"] == k]) for k in NAMES}
    groups = {}
    for name, key in (
        ("high", "group"),
        ("low", "group"),
        ("2025", "year"),
        ("2026", "year"),
        ("marked", "flag"),
        ("zero", "flag"),
        ("plain", "flag"),
    ):
        groups[name] = {
            k: measure([r for r in rows if r[key] == name and r["method"] == k]) for k in NAMES
        }
    by_state = {
        s: {
            k: measure([r for r in rows if r["state"] == s and r["method"] == k])
            for k in ("network", "local")
        }
        for s in STATES
    }
    by_method = {k: [r for r in rows if r["method"] == k] for k in NAMES}
    paired = {}
    for label in ("local", "agents", "shuffle", "older", "half", "history"):
        diffs = defaultdict(lambda: defaultdict(list))
        flips = 0
        for row, ref in zip(by_method["network"], by_method[label], strict=True):
            if (row["day"], row["state"]) != (ref["day"], ref["state"]):
                raise ValueError("unpaired observations")
            flips += int(row["reserve"] != ref["reserve"])
            for key in ("regret", "absolute", "brier"):
                diffs[key][date.fromisoformat(row["day"])].append(row[key] - ref[key])
        paired[label] = {"flips": flips, **{k: interval(v) for k, v in diffs.items()}}
        if label == "local":
            # Exploratory dependence sensitivity. The original four-week analysis is unchanged.
            paired[label]["block_lengths"] = {
                str(w): {key: interval(values, w) for key, values in diffs.items()}
                for w in (1, 8, 13, 26)
            }
    allocation = {}
    policies = {k: [r for r in alloc if r["policy"] == k] for k in STRATEGIES}
    for policy, values in policies.items():
        d = defaultdict(list)
        full = defaultdict(list)
        for r, a in zip(values, policies["interaction"], strict=True):
            if (r["day"], r["state"]) != (a["day"], a["state"]):
                raise ValueError("unpaired policies")
            day = date.fromisoformat(a["day"])
            d[day].append(a["regret"] - r["regret"])
            full[day].append(a["integration_loss"] - r["integration_loss"])
        allocation[policy] = {
            "weekly_evaluations": sum(r["evaluations"] for r in values) / len(d),
            "regret": fmean(r["regret"] for r in values),
            "integration_loss": fmean(r["integration_loss"] for r in values),
            "difference": interval(d),
            "numerical_difference": interval(full),
        }
    perm = {
        m: [fmean(r[m] for r in group) for group in shuffles]
        for m in ["brier", "absolute", "regret"]
    }
    return {
        "main": main,
        "groups": groups,
        "states": by_state,
        "paired": paired,
        "allocation": allocation,
        "sensitivity": {
            key: {k: fmean(v) for k, v in values.items()} for key, values in scenarios.items()
        },
        "permutations": perm,
        "weeks": len({r["day"] for r in rows}),
        "start": rows[0]["day"],
        "end": rows[-1]["day"],
        "unscored": [r["day"] for r in locks if not r["outcome"]],
        "seed": SEED,
        "pilots": REPEATS,
    }


def study(out):
    started = time.monotonic()
    cpu = time.process_time()
    clock = defaultdict(float)
    out.mkdir(parents=True, exist_ok=True)
    history = History()
    pending = None
    metrics = []
    alloc_audit = defaultdict(int)
    alloc = []
    locks = []
    scenarios = defaultdict(lambda: defaultdict(list))
    shuffles = [[] for _ in range(20)]
    high = [1 - row[i] > 0.05 for i, row in enumerate(routing())]
    for r in releases():
        # The current release cannot train the model before its predecessor is scored.
        if pending is not None:
            p, cs, preds, allocation, sensitivity, permutations, audit, identifier = pending
            old = p.origin.current
            if r.week == old.week + WEEK:
                day = old.released.isoformat()
                for key, value in audit.items():
                    alloc_audit[key] += value
                if locks[-1]["frozen"] != identifier:
                    raise ValueError("wrong forecast")
                for i, (s, c, y) in enumerate(zip(STATES, cs, r.prior)):
                    for name, method in preds.items():
                        metrics.append(
                            {
                                "day": day,
                                "state": s,
                                "method": name,
                                "year": day[:4],
                                "group": "high" if high[i] else "low",
                                "flag": "zero"
                                if not old.advance[i]
                                else "marked"
                                if old.stars[i]
                                else "plain",
                                **judge(c, method[i], y),
                            }
                        )
                    for policy, records in allocation.items():
                        prob, g, n = records[i]
                        alloc.append(
                            {
                                "day": day,
                                "state": s,
                                "policy": policy,
                                "p_buy": prob,
                                "regret": max(0.0, c.gain(y)) - prob * c.gain(y),
                                "integration_loss": max(0.0, g) - prob * g,
                                "evaluations": n,
                            }
                        )
                    for key, (contracts, actions) in sensitivity.items():
                        gain = contracts[i].gain(y)
                        for label, acts in actions.items():
                            scenarios[key][label].append(
                                max(0.0, gain) - int(acts[i] == "reserve") * gain
                            )
                    for j, method in enumerate(permutations):
                        shuffles[j].append(judge(c, method[i], y))
                locks[-1]["outcome"] = r.document
            pending = None
        history.observe(r)
        if r.released.year >= 2025:
            start = time.process_time()
            p = Panel(history.freeze())
            clock["shared_panel"] += time.process_time() - start
            pending = predict(p, clock)
            locks.append(
                {
                    "day": r.released.isoformat(),
                    "origin": r.document,
                    "panel": p.id,
                    "frozen": pending[-1],
                    "outcome": "",
                }
            )
            if len(locks) % 10 == 0:
                print(len(locks), r.released, flush=True)
    write_csv(out / "forecasts.csv", metrics)
    write_csv(out / "allocation.csv", alloc)
    write_csv(out / "chronology.csv", locks)
    result = summary(metrics, alloc, scenarios, shuffles, locks)
    result["audit"] = dict(alloc_audit)
    paired = defaultdict(list)
    comparisons = defaultdict(int)
    net = [r for r in metrics if r["method"] == "network"]
    local = [r for r in metrics if r["method"] == "local"]
    for a, b in zip(net, local, strict=True):
        delta = a["regret"] - b["regret"]
        paired[a["day"]].append(delta)
        if a["reserve"] != b["reserve"]:
            comparisons["improved" if delta < 0 else "worse" if delta > 0 else "tied"] += 1
    tot = fsum(fsum(v) for v in paired.values())
    loo = {day: (tot - fsum(values)) / (len(net) - len(values)) for day, values in paired.items()}
    result["influence"] = {"flips": dict(comparisons), "drop_one": loo}
    (out / "study.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    elapsed = {
        "cpu_seconds": time.process_time() - cpu,
        "elapsed_seconds": time.monotonic() - started,
        "stages_cpu": dict(clock),
    }
    (out / "compute.json").write_text(json.dumps(elapsed, indent=2, sort_keys=True) + "\n")
    for k, m in result["main"].items():
        print(k, m["n"], *[round(m[x], 5) for x in ("brier", "absolute", "regret", "saving")])
    for k, m in result["allocation"].items():
        print(k, *[round(m[x], 5) for x in ("weekly_evaluations", "regret", "integration_loss")])
    print(result["paired"]["local"], elapsed)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out", type=Path)
    study(ap.parse_args().out)
