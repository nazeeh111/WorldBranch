"""Portable prospective records. Export the frozen forecasts, never a private database."""

from __future__ import annotations

import json
import os
from contextlib import ExitStack
from datetime import UTC, date, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

from .archive import WEEK, as_of, instant, releases
from .decision import issue, score
from .engine import canonical, digest
from .geo import DATA, STATES
from .ledger import GENESIS, Ledger, _check_issue, target
from .world import Panel, World, position


def export_open(book: Ledger, path):
    """Export a single, complete release cohort with no later events."""
    audit, payload = _open_payload(book)
    _publish_bytes(Path(path), payload)
    return audit


def _open_payload(book):
    audit = book.audit()
    rows = book.events()
    if audit["scored"] or audit["ingested"] or not audit["open"]:
        raise ValueError("use an open cohort ledger")
    validate(rows)
    if rows[-1]["id"] != audit["head"]:
        raise ValueError("journal changed during export")
    return audit, "".join(canonical(row) + "\n" for row in rows).encode()


def _publish_bytes(path, payload):
    # Link only a complete file into place. A retry may reuse exactly the same bytes.
    if not path.exists() and not path.is_symlink():
        with ExitStack() as cleanup:
            with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
                cleanup.callback(Path(tmp.name).unlink, missing_ok=True)
                tmp.write(payload)
                tmp.flush()
                os.fsync(tmp.fileno())
            try:
                os.link(tmp.name, path)
            except FileExistsError:
                pass  # A concurrent publisher won. Verify its file below.
    if path.is_symlink() or not path.is_file() or path.read_bytes() != payload:
        raise FileExistsError("refusing to overwrite a different cohort")


def validate(rows, *, rebuild=False, directory=DATA):
    try:
        return _validate(rows, rebuild, directory)
    except (KeyError, TypeError, IndexError, AttributeError, OverflowError) as exc:
        raise ValueError("invalid cohort record") from exc


def _validate(rows, rebuild, directory):
    prev = GENESIS
    cohort = None
    by_state = {}
    panel = None
    for seq, row in enumerate(rows, 1):
        b = row["body"]
        if (
            set(row) != {"kind", "key", "seq", "parent", "body", "id"}
            or row["kind"] != "issue"
            or type(row["seq"]) is not int
            or row["seq"] != seq
            or row["parent"] != prev
            or row["id"] != digest([prev, "issue", row["key"], b])
            or b["mode"] != "prospective"
        ):
            raise ValueError("bad cohort chain")
        prev = row["id"]
        locked, data = _check_issue(b)
        state = data["state"]
        origin = data["origin"]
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


def _unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate JSON field in cohort")
    return fields


def inspect_open(path, *, directory=DATA, rebuild=True, through=None):
    """Return a separate settlement when a future report is available. Never edit the lock."""
    rows = [
        json.loads(line, object_pairs_hook=_unique_fields)
        for line in Path(path).read_text(encoding="utf8").splitlines()
    ]
    cohort = validate(rows, rebuild=rebuild, directory=directory)
    week = date.fromisoformat(rows[0]["body"]["snapshot"]["origin"]["week"])
    result = {
        "head": rows[-1]["id"],
        "locked": len(rows),
        "week": week.isoformat(),
        "status": "open",
        "scores": {},
    }
    now = datetime.now(UTC)
    for r in releases(through=min(instant(through), now) if through else now, directory=directory):
        if r.week == week + WEEK:
            if any(instant(x["body"]["recorded_at"]) >= r.at for x in rows):
                raise ValueError("outcome predates lock")
            result["scores"] = {s: score(lock, r.prior[position(s)]) for s, lock in cohort.items()}
            result.update(status="scored", source=r.source)
            break
    return result


def publish(when, path, *, db, directory=DATA):
    """Commit all originals before exposing a file. Resume only from matching locks."""
    path = Path(path)
    if path.is_symlink() or path.resolve() == Path(db).resolve():
        raise ValueError("use a separate cohort file")
    existing = path.exists()
    if existing and not Path(db).is_file():
        raise FileExistsError("existing cohort requires its original journal")
    panel = Panel(as_of(when, directory=directory))
    locks = [issue(panel, state) for state in STATES]
    with Ledger(db) as book:
        with book._write():
            if existing and len(book.events()) != len(locks):
                raise FileExistsError("existing cohort requires its complete original journal")
            for lock in locks:
                book._register(lock, prospective=True)
            audit, payload = _open_payload(book)
        _publish_bytes(path, payload)
        return audit
