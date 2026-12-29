"""Prepare local, verified inputs and a PyPI wheel list. No downloads or code execution."""

from __future__ import annotations

import argparse
import json
import tomllib
from pathlib import Path

from .feed import SCRIPT, SCRIPT_HASH, TABLE, TABLE_HASH
from .protocol import sha

LOCK_HASH = "877281f85fe26eb120149503b0b99021fd7e3e577d026f584857d03839595b09"
WHEELS_HASH = "dbe34276db181e086f8d0bd0578422b842c569e1c930b8c94bcbd38574ba6f0b"
# This isolated import path excludes unrelated testing/document-processing packages,
# and platform dependencies conditional on Linux/NVIDIA or Windows.
OMIT = {"pre-commit", "pytest", "pytest-asyncio", "unstructured", "pywin32", "triton"}


def pinned(file, expected):
    block = file.read_bytes()
    if sha(block) != expected:
        raise ValueError(f"Wrong file for {file.name}")
    return block


def selected(lock):
    pkgs = {row["name"]: row for row in tomllib.loads(lock.decode())["package"]}
    pending = ["python-dotenv", "camel-ai", "camel-oasis"]
    seen = set()
    while pending:
        name = pending.pop()
        if name in OMIT or name.startswith("nvidia-") or name in seen:
            continue
        seen.add(name)
        pending.extend(d["name"] for d in pkgs[name].get("dependencies", []))
    rows = []
    for name in sorted(seen):
        p = pkgs[name]
        if p["source"] != {"registry": "https://pypi.org/simple"} or not p.get("wheels"):
            raise ValueError("Missing wheel in pinned lock")
        rows.append(
            name + "==" + p["version"] + " " + " ".join("--hash=" + w["hash"] for w in p["wheels"])
        )
    block = ("\n".join(rows) + "\n").encode()
    if sha(block) != WHEELS_HASH:
        raise ValueError("Wheel list changed")
    return block


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Pinned MiroFish source directory")
    parser.add_argument("tokenizer", type=Path, help="Local o200k_base.tiktoken table")
    parser.add_argument("runtime", type=Path, help="New private runtime directory")
    args = parser.parse_args()
    pins = json.loads(Path(__file__).with_name("upstream.json").read_bytes())
    data = {
        SCRIPT: pinned(args.source / "backend/scripts/run_reddit_simulation.py", SCRIPT_HASH),
        TABLE: pinned(args.tokenizer, TABLE_HASH),
        "wheels.txt": selected(pinned(args.source / "backend/uv.lock", LOCK_HASH)),
    }
    args.runtime.mkdir(mode=0o700, exist_ok=False)
    for path, content in data.items():
        item = args.runtime / path
        item.parent.mkdir(exist_ok=True, parents=True)
        item.write_bytes(content)
    print(
        "Verified inputs. After provisioning,", len(pins), "installed source files will be checked."
    )


if __name__ == "__main__":
    main()
