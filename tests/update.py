"""Rehearse a report update, interruption and recovery in a new directory, with real public counts."""

import argparse
import json
from pathlib import Path

from worldbranch import advance, as_of, issue, releases
from worldbranch.engine import canonical
from worldbranch.server import catalog, dispatch


def frozen(day, folder):
    snapshot = issue(as_of(day), "WA")
    path = folder / (day + ".json")
    with path.open("x") as f:
        f.write(canonical({"forecast_id": snapshot.id, "snapshot": snapshot.thaw()}))
    return path


def expect_failure(fn, message):
    try:
        fn()
    except ValueError as exc:
        if message not in str(exc):
            raise
    else:
        raise AssertionError("inconsistent archive passed")


def rehearsal(path, report=None):
    path.mkdir(parents=True, exist_ok=False)
    original = frozen("2026-07-02", path)
    archived = path / "archived"
    result = advance(original, "20261188", archived)
    assert result["releases"] == 125
    assert result["order"] == ["verify originals", "score", "ingest"]
    assert (
        json.loads((archived / "worldbranch-scores.json").read_text())["scores"]["WA"]["observed"]
        == 5671
    )
    assert advance(original, "20261188", archived)["written"] == []
    # The crash fixture contains only the first two files from a real completed publication.
    partial = path / "interrupted"
    partial.mkdir()
    for name in result["written"][:2]:
        (partial / name).write_bytes((archived / name).read_bytes())
    expect_failure(lambda: list(releases(directory=partial)), "incomplete archive")
    resumed = advance(original, "20261188", partial)
    assert resumed["written"] == ["releases.csv", "worldbranch-ready.json"]
    assert all((archived / k).read_bytes() == (partial / k).read_bytes() for k in result["written"])
    conflict = path / "conflict"
    conflict.mkdir()
    (conflict / "claims.csv").write_bytes(b"unrelated\n")
    expect_failure(lambda: advance(original, "20261188", conflict), "refusing to overwrite")
    assert [p.name for p in conflict.iterdir()] == ["claims.csv"]
    assert (conflict / "claims.csv").read_bytes() == b"unrelated\n"
    assert catalog(partial)["default"] == "2026-07-09"
    options = {"date": "2026-07-02", "state": "WA"}
    view = dispatch("run", options, partial)
    assert view["id"] == result["head"]
    scored = dispatch("settle", {**options, "id": view["id"]}, partial)
    assert scored["settlement"]["result"]["observed"] == 5671
    new = {"date": "2026-07-09", "state": "WA"}
    snapshot = dispatch("run", new, partial)
    assert dispatch("settle", {**new, "id": snapshot["id"]}, partial)["status"] == "open"
    print(
        "Verified score, idempotence, interrupted publication, conflict handling and refreshed views."
    )
    if report:
        earlier = frozen("2026-06-25", path)
        prefix = path / "prefix"
        advance(earlier, "20261132", prefix)
        assert len(list(releases(directory=prefix))) == 124
        fresh = path / "add-report"
        after = advance(original, report, fresh, directory=prefix)
        assert after["new_origin"] == result["new_origin"]
        for name in ("claims.csv", "releases.csv"):
            assert (archived / name).read_bytes() == (fresh / name).read_bytes()
        print(
            "Fresh report matches the archive without access to the later rows in the source prefix."
        )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("directory", type=Path)
    ap.add_argument("--report", type=Path, help="optional local 20261188.txt or 20261188.pdf")
    args = ap.parse_args()
    rehearsal(args.directory, args.report)
