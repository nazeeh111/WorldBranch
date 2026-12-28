"""Check a single successor, score portable originals, then publish a new immutable release prefix."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from hashlib import sha256
from io import StringIO
from itertools import islice
from pathlib import Path

from .archive import WEEK, History, _records, instant, releases
from .decision import issue, score, verify
from .dol import read_next
from .engine import Checkpoint, canonical
from .geo import DATA, NAMES
from .receipts import validate
from .world import World, position


def _restore(text, directory):
    """Require a reproducible single reconstruction or the complete timestamped cohort."""
    try:
        record = json.loads(text)
    except json.JSONDecodeError:
        rows = [json.loads(line) for line in text.splitlines()]
        locks = validate(rows, rebuild=True, directory=directory)
        return (
            "prospective",
            locks,
            rows[-1]["id"],
            max(instant(r["body"]["recorded_at"]) for r in rows),
        )
    if not isinstance(record, dict) or set(record) != {"snapshot", "forecast_id"}:
        raise ValueError("use an exported issue or a complete original cohort")
    lock = Checkpoint(canonical(record["snapshot"]), record["forecast_id"])
    data = verify(lock)
    return "reconstruction", {data["state"]: lock}, lock.id, None


def _lines(path, n):
    with path.open("rb") as stream:
        encoded = b"".join(islice(stream, n))
    if encoded.count(b"\n") != n or b"\r" in encoded:
        raise ValueError("expected normalized LF release files")
    return encoded


def _array(x):
    return (canonical(x) + "\n").encode()


def _checksum(data):
    return sha256(data).hexdigest()


def plan(text, report, *, directory=DATA):
    """Return the complete byte plan. Do not open an incoming report until locks rebuild.

    The supplied report can be a PDF, text view or an eight-digit document number
    already in the tape. A report number is only for an offline historical replay.
    """
    root = Path(directory)
    mode, locks, head, recorded = _restore(text, root)
    origin = next(iter(locks.values())).thaw()["origin"]
    prefix = list(releases(origin["released_at"], root))
    if not prefix or prefix[-1].source != origin:
        raise ValueError("this tape does not contain the locked origin")
    history = History()
    for r in prefix:
        history.observe(r)
    vintage = history.freeze()
    for state, lock in locks.items():
        spec = lock.thaw()
        if issue(vintage, state, World.read(spec["world"])).id != lock.id:
            raise ValueError("original does not reproduce from its dated evidence")

    n = len(prefix)
    index = _lines(root / "releases.csv", 1 + n)
    rows = _lines(root / "claims.csv", 1 + n * len(NAMES))
    expected = prefix[-1].week + WEEK
    document = str(report)
    if re.fullmatch(r"[0-9]{8}", document):
        incoming = next(islice(releases(directory=root), n, n + 1), None)
        if incoming is None or incoming.document != document:
            raise ValueError("that document is not the next release in this tape")
        index2 = _lines(root / "releases.csv", 2 + n)
        rows2 = _lines(root / "claims.csv", 1 + (n + 1) * len(NAMES))
        kind = "archive"
    else:
        incoming, meta, counts = read_next(Path(report))
        index2, rows2 = index + meta, rows + counts
        kind = "local report"
    if incoming.week != expected:
        raise ValueError(f"unresolved, need the exact report for week ending {expected}")
    if incoming.at > datetime.now(timezone.utc):
        raise ValueError("report is not yet released")
    if recorded and recorded >= incoming.at:
        raise ValueError("the prospective record does not precede its outcome")
    if any(i.document == incoming.document for i in prefix):
        raise ValueError("duplicate report document")

    # The complete score is computed before the new observation becomes usable.
    scores = {s: score(lock, incoming.prior[position(s)]) for s, lock in locks.items()}
    receipt = {
        "mode": mode,
        "status": "scored",
        "origin": origin,
        "head": head,
        "source": incoming.source,
        "input": kind,
        "scores": scores,
    }
    known = next(islice(releases(directory=root), n, n + 1), None)
    if known is not None and known.week == expected and known != incoming:
        raise ValueError("incoming report conflicts with this archived week")
    history.observe(incoming)

    # Validate the actual publication bytes as a fresh reader before the first write.
    staged = list(_records(StringIO(index2.decode()), StringIO(rows2.decode()), None))
    if staged != prefix + [incoming]:
        raise ValueError("the staged archive changed an existing observation")
    files = {
        "worldbranch-scores.json": _array(receipt),
        "claims.csv": rows2,
        "releases.csv": index2,
    }
    files["worldbranch-ready.json"] = _array(
        {
            "head": head,
            "new_origin": history.freeze().id,
            "releases": len(staged),
            "order": ["verify originals", "score", "ingest"],
            "sha256": {name: _checksum(payload) for name, payload in files.items()},
        }
    )
    return files


def advance(original, report, destination, *, directory=DATA):
    """Write only new members. A retry verifies existing bytes before resuming."""
    out = Path(destination)
    files = plan(Path(original).read_text(encoding="utf8"), report, directory=directory)
    if out.resolve() == Path(directory).resolve() or out.is_symlink():
        raise ValueError("use a separate destination directory")
    if out.exists():
        if not out.is_dir() or {p.name for p in out.iterdir()} - files.keys():
            raise ValueError("destination is not an empty or matching publication")
        for f in out.iterdir():
            if f.is_symlink() or not f.is_file() or f.read_bytes() != files[f.name]:
                raise ValueError(f"refusing to overwrite a different {f.name}")
    else:
        out.mkdir(parents=True, exist_ok=False)
    written = []
    for name, blob in files.items():
        path = out / name
        if not path.exists():
            with path.open("xb") as stream:
                stream.write(blob)
            written.append(name)
        if path.is_symlink() or path.read_bytes() != blob:
            raise ValueError("publication verification failed")
    receipt = json.loads(files["worldbranch-scores.json"])
    return {
        **json.loads(files["worldbranch-ready.json"]),
        "written": written,
        "source": receipt["source"],
        "scored": len(receipt["scores"]),
        "mode": receipt["mode"],
    }
