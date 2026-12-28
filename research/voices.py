"""Blinded numeric interviews. The model only sees a dated evidence summary, never a label."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import time
from pathlib import Path

from worldbranch import History, Panel, releases
from worldbranch.engine import canonical, digest
from worldbranch.world import position

from .miro import MIRO, OASIS, Runtime

WEIGHTS = "7f4030143c1c477224c5434f8272c662a8b042079a0a584f0a27a1684fe2e1fa"
PROFILES = (
    "You estimate state filing counts. Use revision history.",
    "You check workforce forecasts. Weigh cross-border work.",
)
STUDY = ("CA", "TX", "OH", "MI", "NJ", "MD", "DC", "DE")
PROMPT_BYTES = 1536
CAP = 8


def questions():
    h = History()
    seen = set()
    for r in releases("2026-11-30"):
        h.observe(r)
        month = r.released.month
        if r.released.year != 2026 or month % 2 == 0 or month in seen:
            continue
        seen.add(month)
        panel = Panel(h.freeze())
        change = panel.move()
        for state in STUDY:
            i = position(state)
            contract = panel.contract(state)
            support = " ".join(str(round(x)) for x in panel.local[i])
            prompt = (
                f"Estimate {state} initial unemployment claims by residence next report, same week. "
                f"Advance by liable state {panel.advance[i]}. "
                f"Applying each past revision ratio to this advance gives scenarios: {support}. "
                f"Commuting adjustment {change[i]:+.1f} claims. "
                f"Office capacity {contract.capacity}, optional block {contract.block}. "
                "Reply with your best revised count as one integer only. /no_think"
            )
            yield {
                "release": r.released.isoformat(),
                "state": state,
                "panel": panel.id,
                "prompt": prompt,
            }


def chat(messages):
    text = "".join(
        "<|im_start|>" + m["role"] + "\n" + m["content"] + "<|im_end|>\n" for m in messages
    )
    return text + "<|im_start|>assistant\n<think>\n\n</think>\n\n"


class Local:
    def __init__(self, binary, weights):
        self.binary = binary
        self.weights = weights
        with open(weights, "rb") as f:
            import hashlib

            if hashlib.file_digest(f, "sha256").hexdigest() != WEIGHTS:
                raise ValueError("wrong model")
        version = subprocess.run([binary, "--version"], capture_output=True, text=True, check=True)
        if "7200" not in version.stdout + version.stderr:
            raise ValueError("expected llama.cpp build 7200")
        self.calls = []

    def __call__(self, messages):
        if len(self.calls) >= 2:
            raise ValueError("call budget exceeded")
        text = chat(messages)
        if len(text.encode()) > PROMPT_BYTES:
            raise ValueError("context budget exceeded")
        args = [
            self.binary,
            "-m",
            self.weights,
            "--no-conversation",
            "--no-display-prompt",
            "--no-warmup",
            "--device",
            "none",
            "--threads",
            "1",
            "--threads-batch",
            "1",
            "-c",
            "1024",
            "-ngl",
            "0",
            "--temp",
            "0",
            "--seed",
            "43",
            "-p",
            text,
            "--grammar",
            "root ::= [0-9] [0-9]? [0-9]? [0-9]? [0-9]? [0-9]?",
            "-n",
            str(CAP),
        ]
        start = time.monotonic()
        process = subprocess.run(args, text=True, capture_output=True, timeout=1800, check=True)
        elapsed = round(time.monotonic() - start, 3)
        match = re.fullmatch(r"\s*(\d{1,6})\s*(?:\[end of text\])?\s*", process.stdout)
        if not match:
            raise ValueError(repr(process.stdout[:100]))
        n = int(re.search(r"prompt eval time.*?/\s*(\d+) tokens", process.stderr)[1])
        generated = int(re.search(r"(?m)^.*?:\s+eval time.*?/\s*(\d+) runs", process.stderr)[1])
        self.calls.append(
            {
                "prompt": digest(messages),
                "input_tokens": n,
                "decode_steps": generated,
                "seconds": elapsed,
                "answer": match[1],
            }
        )
        return match[1]


def run_case(case, rt, model, temp):
    question = case["prompt"]
    model.calls = []
    direct = []
    for role in PROFILES:
        direct.append(
            int(
                model(
                    [
                        {"role": "system", "content": role},
                        {"role": "user", "content": question + "\nPeer forecast unavailable."},
                    ]
                )
            )
        )
    solo = model.calls
    model.calls = []
    paired, trace = rt.run(question, PROFILES, model, temp=temp)
    if solo[0]["prompt"] != model.calls[0]["prompt"] or direct[0] != paired[0]:
        raise ValueError("unmatched initial response")
    return {
        **case,
        "direct": solo,
        "miro": model.calls,
        "trace": trace,
        "model_sha256": WEIGHTS,
        "runner": MIRO,
        "oasis": OASIS,
        "seed": 43,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source", type=Path)
    ap.add_argument("binary")
    ap.add_argument("weights")
    ap.add_argument("output", type=Path)
    ap.add_argument("--limit", type=int, default=48)
    args = ap.parse_args()
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    rt = Runtime(args.source)
    model = Local(args.binary, args.weights)
    for j, case in enumerate(questions()):
        if j >= args.limit:
            break
        path = out / (case["release"] + "-" + case["state"] + ".json")
        if path.exists():
            row = json.loads(path.read_text())
            if (
                any(row[k] != v for k, v in case.items())
                or row["model_sha256"] != WEIGHTS
                or len(row["direct"]) != 2
                or len(row["miro"]) != 2
            ):
                raise ValueError(f"invalid existing result {path.name}")
            continue
        result = run_case(case, rt, model, out)
        with path.open("x") as f:
            f.write(canonical(result) + "\n")
        print(
            path.name,
            [(a["answer"], a["seconds"]) for k in ["direct", "miro"] for a in result[k]],
            flush=True,
        )


if __name__ == "__main__":
    main()
