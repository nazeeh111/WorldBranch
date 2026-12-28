"""Verify raw interview logs and score the locked projections on the same cells as the other methods."""

import argparse
import csv
import json
from pathlib import Path
from statistics import fmean

from worldbranch import History, Panel, releases
from worldbranch.archive import WEEK
from worldbranch.engine import digest
from worldbranch.providers import shifted
from worldbranch.world import position

from .evaluate import judge, measure, write_csv
from .voices import CAP, MIRO, OASIS, PROFILES, PROMPT_BYTES, WEIGHTS, chat, questions


def check(case, record):
    for k, v in case.items():
        if record[k] != v:
            raise ValueError((k, case["state"], case["release"]))
    if (record["model_sha256"], record["runner"], record["oasis"], record["seed"]) != (
        WEIGHTS,
        MIRO,
        OASIS,
        43,
    ):
        raise ValueError("unexpected inference configuration")
    if record["trace"] != [
        [0, "interview"],
        [0, "create_post"],
        [1, "search_posts"],
        [1, "interview"],
    ]:
        raise ValueError("invalid interaction log")
    for method in ["direct", "miro"]:
        if len(record[method]) != 2:
            raise ValueError("wrong number of calls")
        for i, call in enumerate(record[method]):
            peer = (
                ("Peer forecast " + record[method][0]["answer"] + ".")
                if method == "miro" and i
                else "Peer forecast unavailable."
            )
            messages = [
                {"role": "system", "content": PROFILES[i]},
                {"role": "user", "content": case["prompt"] + "\n" + peer},
            ]
            if (
                digest(messages) != call["prompt"]
                or len(chat(messages).encode()) > PROMPT_BYTES
                or call["decode_steps"] > CAP
                or not call["answer"].isdigit()
                or not 0 <= int(call["answer"]) < 10**6
            ):
                raise ValueError("unmatched prompt or invalid call")
    if record["direct"][0]["answer"] != record["miro"][0]["answer"]:
        raise ValueError("unmatched initial response")


def evaluate(logs, forecasts, out):
    out.mkdir(exist_ok=True, parents=True)
    records = []
    for case in questions():
        path = logs / (case["release"] + "-" + case["state"] + ".json")
        record = json.loads(path.read_text())
        check(case, record)
        records.append(record)
    h = History()
    pending = {}
    rows = []
    for r in releases():
        for (d, state), entry in pending.items():
            if entry[0] + WEEK != r.week:
                raise ValueError("unsettled case")
            for key, pred in entry[2].items():
                rows.append(
                    {
                        "day": d,
                        "state": state,
                        "method": key,
                        **judge(entry[1], pred, r.prior[position(state)]),
                    }
                )
        pending = {}
        h.observe(r)
        d = r.released.isoformat()
        for record in records:
            if record["release"] == d:
                p = Panel(h.freeze())
                s = record["state"]
                if p.id != record["panel"]:
                    raise ValueError("wrong release prefix")
                c = p.contract(s)
                predicted = {}
                for key in ("direct", "miro"):
                    y = fmean(int(a["answer"]) for a in record[key])
                    predicted[key] = shifted(p.local[position(s)], y, c)
                pending[d, s] = (r.week, c, predicted)
    all_ids = {(r["release"], r["state"]) for r in records}
    if pending or len(all_ids) != 48 or len(rows) != 96:
        raise ValueError("incomplete sample")
    combined = {}
    for model in ("miro", "direct"):
        calls = [a for row in records for a in row[model]]
        combined[model] = measure([r for r in rows if r["method"] == model])
        combined[model]["compute"] = {
            k: sum(a[k] for a in calls) for k in ("input_tokens", "seconds", "decode_steps")
        }
        combined[model]["compute"]["calls"] = len(calls)
    other = []
    with forecasts.open() as f:
        for r in csv.DictReader(f):
            cell = (r["day"], r["state"])
            if cell in all_ids:
                other.append(
                    {
                        k: float(v)
                        if k not in ("day", "state", "method", "year", "group", "flag")
                        else v
                        for k, v in r.items()
                    }
                )
    for model in sorted({r["method"] for r in other}):
        selected = [r for r in other if r["method"] == model]
        if len(selected) != 48 or {(r["day"], r["state"]) for r in selected} != all_ids:
            raise ValueError("case mismatch")
        if any(
            not any(
                a["state"] == b["state"] and a["day"] == b["day"] and a["actual"] == b["actual"]
                for a in rows
            )
            for b in selected
        ):
            raise ValueError("outcome mismatch")
        combined[model] = measure(selected)
    different = sum(int(r["direct"][1]["answer"]) != int(r["miro"][1]["answer"]) for r in records)
    flips = sum(a["reserve"] != b["reserve"] for a, b in zip(rows[::2], rows[1::2]))
    result = {
        "n": len(records),
        "dates": len({r["release"] for r in records}),
        "methods": combined,
        "changed_second_answer": different,
        "changed_action": flips,
    }
    (out / "voice-study.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    (out / "interviews.jsonl").write_text(
        "".join(json.dumps(r, sort_keys=True, ensure_ascii=False) + "\n" for r in records)
    )
    write_csv(out / "voice-scores.csv", rows)
    print(different, flips)
    for m, v in combined.items():
        print(m, v["n"], v["brier"], v["absolute"], v["regret"], v.get("compute"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ("logs", "forecasts", "out"):
        ap.add_argument(name, type=Path)
    a = ap.parse_args()
    evaluate(a.logs, a.forecasts, a.out)
