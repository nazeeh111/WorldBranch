"""Recompute the portable lab downloads on a local interpreter without executing HTML."""

import argparse
import json
import re
import sys
from pathlib import Path

from worldbranch.engine import canonical, digest
from worldbranch.verification import verify_run


def check(path):
    tag = r'<script type="application/json" id="book">(.+?)</script>'
    (packed,) = re.findall(tag, path.read_text(encoding="utf8"), re.S)
    book = json.loads(packed)
    ids = []
    for key in ("bell", "spins", "noise", "stockroom"):
        for case in book[key]:
            item = case["run"] if key == "noise" else case
            payload = {k: v for k, v in item.items() if k != "file"}
            if canonical(payload) != item["file"]:
                raise ValueError(f"{key} replay file differs from the displayed result")
            result = verify_run(payload)
            if result["recomputed_id"] != digest(payload):
                raise ValueError(f"{key} recomputed bytes differ from the stored run")
            ids.append(result["recomputed_id"])
        print(key, len(book[key]), "full replays")
    print(sys.version.split()[0], len(ids), "recomputed records", digest(ids))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("book", type=Path, nargs="?", default=Path("output/casebook.html"))
    check(ap.parse_args().book)
