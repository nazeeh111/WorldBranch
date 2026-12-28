"""Assemble compact, offline studio summaries from the versioned evidence tables."""

import argparse
import json
from pathlib import Path


def assemble(root=Path("results")):
    get = lambda name: json.loads((root / name).read_text())
    simulation = get("pooling.json")
    witness = get("rewiring.json")
    data = {
        "screening": get("screening.json")["2025-26"],
        "rewiring": {k: witness[k] for k in ("n", "count", "limits")},
        "pooling": {k: simulation[k] for k in ("counts", "n", "service_regret", "after_switch")},
        "interviews": get("voice-study.json"),
    }
    if (root / "matched.json").is_file():
        data["matched"] = get("matched.json")
    effort = get("second-look.json")
    data["opinions"] = {
        "direct": effort["arms"]["direct"]["policies"],
        "matched": effort["arms"]["direct"]["matched_to_interaction"],
        "schedules": effort["random_schedules"],
    }
    summary = get("bands.json")
    data["bands"] = {
        m: {
            k: {name: r[name] for name in ("all", "marked", "high", "low")} for k, r in rows.items()
        }
        for m, rows in summary["models"].items()
    }
    b = get("boundary.json")
    data["boundary"] = {
        k: b[k]
        for k in ("cases", "dates", "pairs", "agreement", "overall", "completed_calls", "inference")
    }
    data["boundary"]["allocation"] = {
        arm: {k: v["regret"] for k, v in frame["policies"].items()}
        for arm, frame in b["allocations"].items()
    }
    return data


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("file", type=Path)
    args = ap.parse_args()
    args.file.write_text(json.dumps(assemble(), indent=2, sort_keys=True) + "\n")
