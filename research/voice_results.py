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


def check_call(messages, call):
    """Validate one saved response against the prompt and the local runner's limits."""
    if not isinstance(call, dict):
        raise TypeError("invalid inference receipt")
    if call.get("prompt") != digest(messages) or len(chat(messages).encode()) > PROMPT_BYTES:
        raise ValueError("unmatched or oversized prompt")
    answer = call.get("answer")
    if not (
        isinstance(answer, str) and 1 <= len(answer) <= 6 and answer.isascii() and answer.isdigit()
    ):
        raise ValueError("expected one to six ASCII digits")
    tokens, steps, seconds = (call.get(k) for k in ("input_tokens", "decode_steps", "seconds"))
    if not (
        type(tokens) is int
        and 0 < tokens <= 1024
        and type(steps) is int
        and 0 < steps <= CAP
        and type(seconds) in (int, float)
        and 0 <= seconds <= 1800
    ):
        raise ValueError("invalid token counts or elapsed time")


def check(case, record):
    if not isinstance(record, dict):
        raise TypeError("invalid interview record")
    for k, v in case.items():
        if record.get(k) != v:
            raise ValueError((k, case["state"], case["release"]))
    configuration = {"model_sha256": WEIGHTS, "runner": MIRO, "oasis": OASIS, "seed": 43}
    if any(record.get(k) != v for k, v in configuration.items()):
        raise ValueError("unexpected inference configuration")
    if record.get("trace") != [
        [0, "interview"],
        [0, "create_post"],
        [1, "search_posts"],
        [1, "interview"],
    ]:
        raise ValueError("invalid interaction log")
    for method in ["direct", "miro"]:
        if not isinstance(record.get(method), list) or len(record[method]) != 2:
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
            check_call(messages, call)
    # Repeated calls use the same prompt and decoding configuration. Time can vary.
    initial, repeat = record["direct"][0], record["miro"][0]
    if any(initial[k] != repeat[k] for k in ("answer", "input_tokens", "decode_steps")):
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
