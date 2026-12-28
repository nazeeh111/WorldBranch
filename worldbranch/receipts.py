"""Portable prospective records. Export the frozen forecasts, never a private database."""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

from .archive import WEEK, as_of, instant, releases
from .decision import issue, score, verify
from .engine import Checkpoint, canonical, digest
from .geo import DATA, STATES
from .ledger import GENESIS, Ledger, target
from .world import Panel, World, position


def export_open(book: Ledger, path):
    """Export a single, complete release cohort with no later events."""
    audit = book.audit()
    rows = list(book.events())
    if audit["scored"] or audit["ingested"] or not audit["open"]:
        raise ValueError("use an open cohort ledger")
    validate(rows)
    with Path(path).open("x", encoding="utf8", newline="\n") as f:
        for row in rows:
            f.write(canonical(row) + "\n")
    return audit


def validate(rows, *, rebuild=False, directory=DATA):
    prev = GENESIS
    cohort = None
    by_state = {}
    panel = None
    for seq, row in enumerate(rows, 1):
        b = row["body"]
        if (
            row["kind"] != "issue"
            or row["seq"] != seq
            or row["parent"] != prev
            or row["id"] != digest([prev, "issue", row["key"], b])
            or b["mode"] != "prospective"
        ):
            raise ValueError("bad cohort chain")
        prev = row["id"]
        locked = Checkpoint(canonical(b["snapshot"]), b["forecast_id"])
        data = verify(locked)
        state = data["state"]
        origin = data["origin"]
        at = instant(b["recorded_at"])
        close = date.fromisoformat(origin["week"]) + timedelta(days=11)
        if at < instant(origin["released_at"]) or at.date() >= close:
            raise ValueError("not inside prospective window")
        if cohort is None:
            cohort = origin
            if rebuild:
                panel = Panel(as_of(origin["released_at"], directory=directory))
        if state in by_state or origin != cohort or row["key"] != target(data):
            raise ValueError("inconsistent cohort")
        if rebuild and issue(panel, state, World.read(data["world"])).id != locked.id:
            raise ValueError("reconstruction failed")
        by_state[state] = locked
    if set(by_state) != set(STATES):
        raise ValueError("incomplete cohort")
    return by_state


def inspect_open(path, *, directory=DATA, rebuild=True, through=None):
    """Return a separate settlement when a future report is available. Never edit the lock."""
    rows = [json.loads(line) for line in Path(path).read_text(encoding="utf8").splitlines()]
    cohort = validate(rows, rebuild=rebuild, directory=directory)
    week = date.fromisoformat(rows[0]["body"]["snapshot"]["origin"]["week"])
    result = {
        "head": rows[-1]["id"],
        "locked": len(rows),
        "week": week.isoformat(),
        "status": "open",
        "scores": {},
    }
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc)
    for r in releases(through=min(instant(through), now) if through else now, directory=directory):
        if r.week == week + WEEK:
            if any(instant(x["body"]["recorded_at"]) >= r.at for x in rows):
                raise ValueError("outcome predates lock")
            result["scores"] = {s: score(lock, r.prior[position(s)]) for s, lock in cohort.items()}
            result.update(status="scored", source=r.source)
            break
    return result


def publish(when, path, *, db, directory=DATA):
    panel = Panel(as_of(when, directory=directory))
    with Ledger(db) as book:
        for state in STATES:
            book.register(issue(panel, state), prospective=True)
        return export_open(book, path)
