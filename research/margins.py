"""Select the matched boundary cases from release prefixes and collect restricted local interviews.

The selector reads only dated inputs. Closed origins are defined by the two
point-in-time exclusions documented in the original retrospective study.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import fmean

from worldbranch import History, Panel, World, releases
from worldbranch.engine import canonical, digest
from worldbranch.geo import STATES
from worldbranch.world import position

from .miro import Runtime
from .voice_results import check
from .voices import CAP, PROFILES, PROMPT_BYTES, Local, chat, run_case

FROZEN = Path(__file__).resolve().parents[1] / "results" / "boundary-cases.jsonl"
OPEN = {"2025-09-25", "2026-12-23"}


def screen():
    history = History()
    pair = 0
    for release in releases("2026-12-23"):
        day = release.released.isoformat()
        history.observe(release)
        if day < "2025-01-01" or day in OPEN:
            continue
        panel = Panel(history.freeze())
        shifts = [panel.move(w) for w in (World(), World(graph="acs15"), World(strength=0.5))]
        varying, stable = {}, {}
        for i, s in enumerate(STATES):
            contract = panel.contract(s)
            gains = [fmean(contract.gain(x + d[i]) for x in panel.local[i]) for d in shifts]
            bucket = varying if min(gains) <= 1e-9 < max(gains) else stable
            bucket[s] = abs(fmean(gains)) / contract.block
        for state, margin in varying.items():
            other = min(stable, key=lambda s: (abs(stable[s] - margin), s))
            pair += 1
            for office, attribute, distance in [
                (state, "sensitive", margin),
                (other, "stable", stable.pop(other)),
            ]:
                i = position(office)
                contract = panel.contract(office)
                raw = panel.advance[i]
                scenarios = [round(x) for x in panel.local[i]]
                offsets = [round(d[i], 1) for d in shifts]
                description = (
                    "historical counts because the latest advance was zero"
                    if not raw
                    else "prior revisions scaled to the advance"
                )
                prompt = (
                    f"Estimate {office} initial unemployment claims by residence in the next report, same week. "
                    f"Advance by liable state {raw}. Local scenarios from {description}: "
                    + " ".join(map(str, scenarios))
                    + ". "
                    "Add one cross-border adjustment to every scenario, giving equal weight to these three possibilities: "
                    + " ".join(f"{v:+.1f}" for v in offsets)
                    + " claims. "
                    f"Office capacity {contract.capacity}, optional block {contract.block}. "
                    "Each reserved slot costs 802 cents, rush costs 1203 cents. "
                    "Give your best revised count as one integer only. /no_think"
                )
                for role in PROFILES:
                    dummy = [
                        {"role": "system", "content": role},
                        {
                            "role": "user",
                            "content": prompt + "\nPeer forecast unavailable." + " _" * 8,
                        },
                    ]
                    if len(chat(dummy).encode()) > PROMPT_BYTES:
                        raise ValueError("excess prompt")
                yield {
                    "release": day,
                    "state": office,
                    "panel": panel.id,
                    "prompt": prompt,
                    "pair": pair,
                    "group": attribute,
                    "screen_margin": round(distance, 10),
                }


def verify_cases():
    saved = FROZEN.read_text().splitlines()
    cases = list(screen())
    if [canonical(r) for r in cases] != saved or len(cases) != 46:
        raise ValueError("boundary population or prompts drifted")
    if len({(r["release"], r["state"]) for r in cases}) != len(cases):
        raise ValueError("reused a case")
    return cases


def masked_messages(case, record):
    gap = record["miro"][1]["input_tokens"] - record["direct"][1]["input_tokens"]
    if not 0 <= gap <= 8:
        raise ValueError("unexpected peer token difference")
    return [
        {"role": "system", "content": PROFILES[1]},
        {"role": "user", "content": case["prompt"] + "\nPeer forecast unavailable." + " _" * gap},
    ]


def verify_control(case, record, control):
    msgs = masked_messages(case, record)
    if not (
        control["prompt"] == digest(msgs)
        and len(chat(msgs).encode()) <= PROMPT_BYTES
        and control["input_tokens"] == record["miro"][1]["input_tokens"]
        and 0 < control["decode_steps"] <= CAP
        and control["answer"].isdigit()
        and int(control["answer"]) < 10**6
    ):
        raise ValueError("invalid length control")


class CachedModel:
    """A receipt is written once per position. Resume replays it only after checking the prompt."""

    def __init__(self, local, path):
        self.local = local
        self.path = path
        self.calls = []
        self.seen = 0

    def __call__(self, messages):
        self.seen += 1
        if self.seen > 5:
            raise ValueError("exceeded call allowance")
        path = self.path.with_suffix(f".call{self.seen}.json")
        if path.exists():
            receipt = json.loads(path.read_text())
        else:
            self.local.calls = []
            self.local(messages)
            receipt = self.local.calls[0]
            with path.open("x") as target:
                target.write(canonical(receipt) + "\n")
        if (
            receipt["prompt"] != digest(messages)
            or not receipt["answer"].isdigit()
            or not 0 < receipt["decode_steps"] <= CAP
        ):
            raise ValueError("invalid previous inference")
        self.calls.append(receipt)
        return receipt["answer"]


def collect(source, binary, weights, root, limit=46):
    tasks = verify_cases()
    runtime = Runtime(source)
    local = Local(binary, weights)
    root.mkdir(parents=True, exist_ok=True)
    if not 1 <= limit <= 46:
        raise ValueError("choose a limit between 1 and 46")
    for case in tasks[:limit]:
        path = root / (case["release"] + "-" + case["state"] + ".json")
        if path.exists():
            row = json.loads(path.read_text())
            check(case, row)
            verify_control(case, row, row["masked"])
            print("verified", path.name, flush=True)
            continue
        model = CachedModel(local, path)
        r = run_case(case, runtime, model, root)
        check(case, r)
        model.calls = []
        model(masked_messages(case, r))
        if model.seen != 5:
            raise ValueError("wrong model call count")
        r["masked"] = model.calls[0]
        verify_control(case, r, r["masked"])
        with path.open("x") as out:
            out.write(canonical(r) + "\n")
        print("recorded", case["pair"], path.name, case["group"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("binary")
    parser.add_argument("weights")
    parser.add_argument("root", type=Path)
    parser.add_argument("--limit", type=int, default=46)
    collect(**vars(parser.parse_args()))
