"""Rebuild native-runner scores on unmodified public evidence, with no inference or network."""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path
from random import Random
from statistics import fmean, median

from worldbranch import History, Panel, World, releases
from worldbranch.archive import WEEK
from worldbranch.engine import digest, integer
from worldbranch.geo import STATES
from worldbranch.providers import shifted

from .evaluate import judge, measure
from .native_cases import CASES, ROOT, evidence, material
from .native_runner.protocol import CAPS, LIMIT, MAX_REQUESTS, cases, direct, encode, sha

RESULTS = ROOT / "results"
ARMS = ("local", "mix", "records", "first", "direct", "native", "control")
EXAMPLE = RESULTS / "native-receipts.jsonl"


def _check_call(c, phase, cap):
    if c["phase"] != phase or c["max_tokens"] != cap or isinstance(c["max_tokens"], bool):
        raise ValueError("wrong native call assignment or allowance")
    integer(c["body_bytes"], "request bytes", 1, LIMIT)
    for k in ("request_sha256", "messages_sha256", "response_sha256"):
        if k == "response_sha256" and c.get(k) is None and c.get("answer") is None:
            continue
        if not isinstance(c[k], str) or not re.fullmatch("[a-f0-9]{64}", c[k]):
            raise ValueError("wrong inference digest shape")
    if c["answer"] is not None:
        integer(c["answer"], "forecast", 0, 99999999)
        if phase == "action" or c["reason"] != "stop":
            raise ValueError("an activation or incomplete answer cannot be scored")
    valid = c["answer"] is not None or c["reason"] == "tool_calls"
    for k, bound in (("input_tokens", 10**6), ("output_tokens", cap)):
        if valid or c[k] is not None:
            integer(c[k], k, 0, bound)
    if c["seconds"] is not None and (not math.isfinite(c["seconds"]) or c["seconds"] < 0):
        raise ValueError("invalid duration")


def check_receipt(case, row):
    """Match request hashes for reconstructible direct messages, and check native metadata.

    Authenticating the actual upstream IPC, database writes and model bytes
    also needs the private run directory. See research.native_runner.verify.
    """
    if any(row[k] != case[k] for k in case if k != "question") or row["question_sha256"] != sha(
        case["question"].encode()
    ):
        raise ValueError("evidence and receipt disagree")
    nd, nn = len(row["direct"]), len(row["native"])
    nc = int(row["control"] is not None)
    if max(nd, nn) > 3 or nd + nn + nc != row["calls"] or row["reused"] != nc * 2:
        raise ValueError("call accounting mismatch")
    for i, c in enumerate(row["direct"]):
        _check_call(c, "direct", CAPS[i])
        expected = direct(case["question"], i)
        sent = encode(expected)
        if (
            sha(sent) != c["request_sha256"]
            or len(sent) != c["body_bytes"]
            or sha(encode(expected["messages"])) != c["messages_sha256"]
        ):
            raise ValueError("question or role mismatch")
    for i, c in enumerate(row["native"]):
        _check_call(c, ("action", "action", "interview")[i], CAPS[i])
    if row["direct_status"] not in ("ok", "failed") or (row["direct_status"] == "ok") != (
        nd == 3 and all(x["answer"] is not None for x in row["direct"])
    ):
        raise ValueError("uncertain direct status")
    if row["native_status"] not in ("ok", "invalid", "failed") or row["control_status"] not in (
        "ok",
        "failed",
        "unavailable",
    ):
        raise ValueError("unexpected native status")
    checked = row["checks"]
    if row["native_status"] == "ok" and (
        nn != 3
        or row["native"][-1]["answer"] is None
        or not all(checked[x] is True for x in ("wire", "sqlite", "stopped"))
    ):
        raise ValueError("incomplete native case")
    if nc:
        c = row["control"]
        _check_call(c, "control", CAPS[2])
        if not checked["vote"] or nn != 3:
            raise ValueError("control requested without a visible vote")
        if row["control_status"] == "ok":
            last = row["native"][-1]
            if (
                not checked["only_score_changed"]
                or c["answer"] is None
                or c["messages_sha256"] == last["messages_sha256"]
                or c["body_bytes"] != last["body_bytes"]
            ):
                raise ValueError("the controlled edit was not verified")
    elif row["control_status"] == "ok":
        raise ValueError("missing control")
    return row["calls"]


def inputs(log=EXAMPLE):
    if material() != CASES.read_text():
        raise ValueError("frozen prompt selector drifted")
    fixed = cases()
    rows = [json.loads(r) for r in Path(log).read_text().splitlines()]
    gross = sum(check_receipt(c, r) for c, r in zip(fixed, rows, strict=True))
    if gross > MAX_REQUESTS:
        raise ValueError("runner budget exceeded")
    return list(zip(fixed, rows, strict=True))


def project(panel, case, r):
    shifts = [panel.move(w) for w in (World(), World(graph="acs15"), World(strength=0.5))]
    c, x, delta, question = evidence(panel, STATES.index(case["state"]), shifts)
    if case["panel"] != panel.id or case["question"] != question:
        raise ValueError("unmatched original panel")
    # Reuse the predeclared stochastic record movements and empirical spread.
    generator = Random(1701 + int(digest(question)[:16], 16))
    mix, records = [], []
    visits = 0
    for v in x:
        for d in delta:
            mix.append(max(0, v + d))
            n = max(v, math.ceil(d)) if d >= 0 else v
            p = min(1.0, abs(d) / n) if n else 0
            moved = sum(generator.random() < p for _ in range(n))
            records.append(v + moved if d >= 0 else v - moved)
            visits += n
    projections = {
        "local": c.forecast(x * 3),
        "mix": c.forecast(mix),
        "records": c.forecast(records),
    }
    if r["direct"] and r["direct"][0]["answer"] is not None:
        projections["first"] = shifted(mix, r["direct"][0]["answer"], c)
    if r["direct_status"] == "ok":
        projections["direct"] = shifted(mix, median(t["answer"] for t in r["direct"]), c)
    if r["native_status"] == "ok":
        projections["native"] = shifted(mix, r["native"][-1]["answer"], c)
    if r["control_status"] == "ok":
        projections["control"] = shifted(mix, r["control"]["answer"], c)
    return c, projections, visits


def settle(pending, next_release):
    for case, origin, contract, forecasts, ident in pending:
        if next_release.week != origin.week + WEEK:
            raise ValueError("inexact next week in native evaluation")
        if digest([case, forecasts]) != ident:
            raise ValueError("forecast changed after lock")
        observed = next_release.prior[STATES.index(case["state"])]
        for name, projection in forecasts.items():
            yield {
                "day": case["day"],
                "state": case["state"],
                "label": case["label"],
                "method": name,
                "id": case["id"],
                "projection": ident,
                "origin": origin.document,
                "settlement": next_release.document,
                "reported": next_release.released.isoformat(),
                "capacity": contract.capacity,
                "block": contract.block,
                **judge(contract, projection, observed),
            }


def cost(calls):
    summary = {"calls": len(calls)}
    for name in ("body_bytes", "input_tokens", "output_tokens", "max_tokens", "seconds"):
        values = [x[name] for x in calls if x.get(name) is not None]
        summary[name] = round(math.fsum(values), 4)
        if len(values) != len(calls):
            summary[name + "_missing"] = len(calls) - len(values)
    return summary


def comparison(scores, reference):
    a = {x["id"]: x for x in scores if x["method"] == "native"}
    b = {x["id"]: x for x in scores if x["method"] == reference}
    ids = sorted(a.keys() & b.keys())
    if not ids:
        return {"n": 0}
    change = [i for i in ids if a[i]["reserve"] != b[i]["reserve"]]
    gain = {i: a[i]["regret"] - b[i]["regret"] for i in ids}
    omitted = {
        d: fmean(gain[i] for i in ids if a[i]["day"] != d)
        for d in sorted({a[i]["day"] for i in ids})
        if any(a[i]["day"] != d for i in ids)
    }
    result = {
        "n": len(ids),
        "reference": reference,
        "points_changed": sum(a[i]["median"] != b[i]["median"] for i in ids),
        "actions_changed": len(change),
        "helped": sum(gain[i] < 0 for i in change),
        "hurt": sum(gain[i] > 0 for i in change),
        "tied": sum(gain[i] == 0 for i in change),
        "differences": {
            k: fmean(a[i][k] - b[i][k] for i in ids)
            for k in ("regret", "brier", "absolute", "cost", "covered")
        },
        "drop_one_date": omitted,
        "by_case": gain,
    }
    return result


def _stable(v):
    if isinstance(v, dict):
        return {k: _stable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_stable(x) for x in v]
    return round(v, 9) if type(v) is float else v


def summarize(scores, receipts, draws):
    paired = {p["id"] for p in receipts if p["direct_status"] == p["native_status"] == "ok"}
    control = {p["id"] for p in receipts if p["control_status"] == p["native_status"] == "ok"}
    direct_calls = [c for r in receipts for c in r["direct"]]
    feed_calls = [c for r in receipts for c in r["native"]]
    sensitivity = [r["control"] for r in receipts if r["control"]]
    volume = cost(direct_calls + feed_calls + sensitivity)
    if volume["calls"] != sum(x["calls"] for x in receipts):
        raise ValueError("usage mismatch")
    groups = {
        "all": scores,
        "paired": [v for v in scores if v["id"] in paired],
        "high": [v for v in scores if v["id"] in paired and v["label"] == "high"],
        "low": [v for v in scores if v["id"] in paired and v["label"] == "low"],
        "vote": [v for v in scores if v["id"] in control],
    }
    return _stable(
        {
            "schema": "worldbranch.native-study/1",
            "cases": len(receipts),
            "paired": len(paired),
            "calls": {
                "total": volume,
                "native": cost(feed_calls),
                "direct": cost(direct_calls),
                "control": cost(sensitivity),
                "control_reused": sum(r["reused"] for r in receipts),
                "control_changed_input_tokens": sum(
                    r["control"]["input_tokens"] != r["native"][-1]["input_tokens"]
                    for r in receipts
                    if r["id"] in control
                ),
                "direct_paired": cost(
                    [c for r in receipts if r["id"] in paired for c in r["direct"]]
                ),
                "native_paired": cost(
                    [c for r in receipts if r["id"] in paired for c in r["native"]]
                ),
                "runner_seconds": math.fsum(r["runner_seconds"] for r in receipts),
                "runner_cpu_seconds": math.fsum(r["runner_cpu_seconds"] for r in receipts),
                "record_draws": draws,
                "numeric_scenarios": 78 * len(receipts),
            },
            "statuses": {
                k: dict(Counter(r[k + "_status"] for r in receipts))
                for k in ("direct", "native", "control")
            },
            "votes_delivered": sum(r["checks"]["vote"] for r in receipts),
            "private_feed_actions": dict(sum([Counter(q["actions"]) for q in receipts], Counter())),
            "comparisons": {
                r: comparison(scores, r)
                for r in ("direct", "control", "first", "local", "mix", "records")
            },
            "groups": {
                s: {k: measure([r for r in rows if r["method"] == k]) for k in ARMS}
                for s, rows in groups.items()
            },
        }
    )


def run(out, log=EXAMPLE):
    pairs = inputs(log)
    scheduled = defaultdict(list)
    for c, r in pairs:
        scheduled[c["day"]].append((c, r))
    h = History()
    pending = []
    scores = []
    draws = 0
    for release in releases():
        # Settle fully before this document enters the new dated panel.
        scores.extend(settle(pending, release))
        pending = []
        h.observe(release)
        day = release.released.isoformat()
        if day in scheduled:
            p = Panel(h.freeze())
            for case, r in scheduled.pop(day):
                contract, projections, count = project(p, case, r)
                draws += count
                pending.append((case, release, contract, projections, digest([case, projections])))
    if pending or scheduled or len({r["id"] for r in scores}) != len(pairs):
        raise ValueError("native release schedule not completely resolved")
    result = summarize(scores, [r for _, r in pairs], draws)
    out.mkdir(parents=True, exist_ok=True)
    with (out / "native-scores.csv").open("x", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(scores[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(_stable(scores))
    with (out / "native-study.json").open("x", encoding="utf-8") as f:
        f.write(json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n")
    print(
        "Scored",
        result["cases"],
        "cases,",
        result["paired"],
        "paired,",
        result["calls"]["total"]["calls"],
        "recorded model requests",
    )
    print("Native minus direct", result["comparisons"]["direct"].get("differences", {}))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--receipts", type=Path, default=EXAMPLE)
    args = parser.parse_args()
    run(args.out, args.receipts)
