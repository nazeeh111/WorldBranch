"""Check the exact blobs exported by both session flows using the installed CLI."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from worldbranch.engine import digest
from worldbranch.verification import read_record, verify_run


def require_trace(trace):
    core = {k: v for k, v in trace.items() if k != "id"}
    if digest(core) != trace["id"]:
        raise AssertionError("trace was renumbered during export")


def check(folder):
    for prefix in ("book", "session"):
        file = folder / f"{prefix}-worldbranch-2026-07-02-WA"
        for label in (
            "stockroom",
            "market-run",
            "council-731",
            "council-775",
            "spin-network",
            "measurement-2026-12-23-NH-25",
            "worldbranch-2026-07-02-WA-pool",
            "bell-trials",
            "noise-trials",
            "worldbranch-2026-07-02-WA-original",
        ):
            result = verify_run(read_record(folder / f"{prefix}-{label}.json"))
            if not result["matches"]:
                raise AssertionError(label)
        verify_run(read_record(f"{file}-replay.json"), original=read_record(f"{file}-lock.json"))
        for variant, gain in (("original", -135.02), ("lock", 7.30)):
            raw = subprocess.check_output(
                [sys.executable, "-m", "worldbranch", "frozen", f"{file}-{variant}.json"]
            )
            pair = json.loads(raw)
            if round(pair["gain"], 2) != gain:
                raise AssertionError("wrong forecast")
            require_trace(pair["trace"])
            if variant == "lock" and pair != json.loads(Path(f"{file}-replay.json").read_text()):
                raise AssertionError("exported branches changed")
            print(prefix, variant, pair["forecast_id"], pair["gain"])
        market = json.loads((folder / f"{prefix}-market-run.json").read_text())
        spec = json.loads((folder / f"{prefix}-market.json").read_text())
        assert spec == market["world"]
        via_cli = json.loads(
            subprocess.check_output(
                [
                    sys.executable,
                    "-m",
                    "worldbranch",
                    "market",
                    str(folder / f"{prefix}-market.json"),
                ]
            )
        )
        for k, v in market["result"].items():
            if v != (via_cli["trace"]["branches"] if k == "branches" else via_cli[k]):
                raise AssertionError(f"market {k} differs between browser and CLI")
        edited = json.loads((folder / f"{prefix}-council-731.json").read_text())
        assert edited["world"] == spec
        outcome = json.loads(
            subprocess.check_output(
                [
                    sys.executable,
                    "-m",
                    "worldbranch",
                    "council",
                    str(folder / f"{prefix}-market.json"),
                    "--ratio",
                    "0.17",
                    "--price",
                    "731",
                ]
            )
        )
        del outcome["caveats"], outcome["checkpoint"]
        if outcome != edited["result"]:
            raise AssertionError("custom council differs from the SDK")
        for name, command in (
            ("spin-network", ["spins"]),
            ("council-775", ["council", "--price", "775"]),
            (
                "measurement-2026-12-23-NH-25",
                ["measurement", "2026-12-23", "NH", "--cost-cents", "25"],
            ),
        ):
            saved = json.loads((folder / f"{prefix}-{name}.json").read_text())
            current = json.loads(
                subprocess.check_output([sys.executable, "-m", "worldbranch", *command])
            )
            if saved != current:
                raise AssertionError(f"CLI and studio differ for {name}")
        bell = json.loads((folder / f"{prefix}-bell-trials.json").read_text())
        require_trace(bell["trace"])
        run = json.loads((folder / f"{prefix}-noise-trials.json").read_text())
        require_trace(run["trace"])
        rerun = json.loads(
            subprocess.check_output(
                [sys.executable, "-m", "worldbranch", "noise", str(folder / f"{prefix}-noise.json")]
            )
        )
        if run != rerun:
            raise AssertionError("downloaded program does not reproduce the complete run")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    check(parser.parse_args().directory)
