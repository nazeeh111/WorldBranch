"""Write-once original forecasts, followed by score then ingest in one SQLite transaction."""

from __future__ import annotations

import json
import re
import sqlite3
from contextlib import closing, contextmanager
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

from .archive import EASTERN, WEEK, Release, instant, releases, stamp
from .decision import issue, score, verify
from .engine import Checkpoint, canonical, digest, integer
from .geo import DATA, STATES, document_url
from .world import World, position

GENESIS = "0" * 64
_DEFAULT_WORLD = World()
SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
 seq INTEGER PRIMARY KEY,
 kind TEXT NOT NULL CHECK(kind IN ('issue','score','ingest')),
 target TEXT NOT NULL, body TEXT NOT NULL, parent TEXT NOT NULL,
 id TEXT UNIQUE NOT NULL, UNIQUE(kind,target));
CREATE TRIGGER IF NOT EXISTS keep_events BEFORE DELETE ON events
BEGIN SELECT RAISE(ABORT, 'append only'); END;
CREATE TRIGGER IF NOT EXISTS fix_events BEFORE UPDATE ON events
BEGIN SELECT RAISE(ABORT, 'append only'); END;
"""


def target(data):
    return data["origin"]["week"] + "/" + data["state"]


def _checkpoint(record):
    return Checkpoint(canonical(record["snapshot"]), record["forecast_id"])


def _source_week(source):
    """Check the calendar and identity fields preserved from a Release."""
    week = date.fromisoformat(source["week"])
    released = instant(source["released_at"]).astimezone(EASTERN)
    document = source["document"]
    if (
        set(source) != {"week", "released_at", "document", "url", "table"}
        or week.weekday() != 5
        or week.isoformat() != source["week"]
        or (released.date() - week).days not in (4, 5, 6)
        or released.time() != time(8, 30)
        or stamp(released) != source["released_at"]
        or not re.fullmatch(r"\d{8}", document)
        or not re.fullmatch("[0-9a-f]{64}", source["table"])
        or source["url"] != document_url(document)
    ):
        raise ValueError("invalid release source")
    return week


def _check_issue(record):
    """Apply the same original and registration rules to journals and portable locks."""
    if set(record) != {"mode", "recorded_at", "forecast_id", "snapshot"} or record["mode"] not in (
        "prospective",
        "reconstruction",
    ):
        raise ValueError("invalid issue record")
    locked = _checkpoint(record)
    data = verify(locked)
    position(data["state"])
    origin = data["origin"]
    week = _source_week(origin)
    at = instant(record["recorded_at"])
    if stamp(at) != record["recorded_at"] or at < instant(origin["released_at"]):
        raise ValueError("invalid registration time")
    if record["mode"] == "prospective" and at.date() >= week + timedelta(days=11):
        raise ValueError("prospective registration window closed")
    return locked, data


def _has_schema(db):
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not tables:
        return False
    if tables != {"events"}:
        raise ValueError("refusing an unrelated database")
    fields = ("kind", "target", "body", "parent", "id")
    columns = [(r[1], r[2], r[3], r[5]) for r in db.execute("PRAGMA table_info(events)")]
    if columns != [("seq", "INTEGER", 0, 1), *((field, "TEXT", 1, 0) for field in fields)]:
        raise ValueError("unrecognized event schema")
    triggers = db.execute(
        "SELECT name FROM sqlite_master WHERE type='trigger' AND tbl_name='events'"
    )
    if not {"keep_events", "fix_events"} <= {r[0] for r in triggers}:
        raise ValueError("missing append-only journal triggers")
    return True


def _events(db):
    for s, k, t, b, p, i in db.execute("SELECT * FROM events ORDER BY seq"):
        body = json.loads(b)
        if not isinstance(body, dict) or canonical(body) != b:
            raise ValueError("invalid event body")
        yield {"seq": s, "kind": k, "key": t, "body": body, "parent": p, "id": i}


class Ledger:
    """An auditable ordering, not a substitute for an external timestamp or a backup."""

    def __init__(self, path=":memory:"):
        self.db = sqlite3.connect(path, isolation_level=None, timeout=20)
        try:
            self._checked = self._version()
            if _has_schema(self.db):
                self.audit()
            self.db.executescript(SCHEMA)
        except Exception:
            self.db.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.db.close()

    def _version(self):
        # total_changes covers this handle, data_version covers other connections.
        return self.db.total_changes, self.db.execute("PRAGMA data_version").fetchone()[0]

    @contextmanager
    def _write(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            if self._version() != self._checked:
                self.audit()
            yield
            version = self._version()
            self.db.commit()
            self._checked = version
        except BaseException:
            self.db.rollback()
            raise

    def _get(self, kind, key):
        row = self.db.execute(
            "SELECT body FROM events WHERE kind=? AND target=?", (kind, key)
        ).fetchone()
        return json.loads(row[0]) if row else None

    def _append(self, kind, key, body):
        last = self.db.execute("SELECT id FROM events ORDER BY seq DESC LIMIT 1").fetchone()
        parent = last[0] if last else GENESIS
        event = digest([parent, kind, key, body])
        before = self.db.total_changes
        inserted = self.db.execute(
            "INSERT INTO events(kind,target,body,parent,id) VALUES (?,?,?,?,?)",
            (kind, key, canonical(body), parent, event),
        )
        # A trigger can suppress a write without raising a SQLite exception.
        if inserted.rowcount != 1 or self.db.total_changes != before + 1:
            raise ValueError(f"{kind} event was not recorded")
        return event

    def register(self, snapshot: Checkpoint, *, prospective=False):
        with self._write():
            return self._register(snapshot, prospective=prospective)

    def _register(self, snapshot, *, prospective):
        """Register inside the caller's transaction, including a whole portable cohort."""
        data = verify(snapshot)
        key = target(data)
        kind = "prospective" if prospective else "reconstruction"
        prev = self._get("issue", key)
        if prev:
            if prev["forecast_id"] != snapshot.id or prev["mode"] != kind:
                raise ValueError("original already locked for this state and week")
            return prev
        now = datetime.now(UTC)
        if instant(data["origin"]["released_at"]) > now:
            raise ValueError("origin in the future")
        week = date.fromisoformat(data["origin"]["week"])
        if self.db.execute(
            "SELECT 1 FROM events WHERE kind='ingest' AND target>=? LIMIT 1",
            ((week + WEEK).isoformat(),),
        ).fetchone():
            raise ValueError("outcome already ingested")
        record = {
            "mode": kind,
            "recorded_at": stamp(now),
            "forecast_id": snapshot.id,
            "snapshot": data,
        }
        _check_issue(record)
        self._append("issue", key, record)
        return record

    def ingest(self, release: Release):
        """Replay-safe. A score or persistence failure prevents the update becoming visible."""
        key = release.week.isoformat()
        previous = (release.week - WEEK).isoformat()
        with self._write():
            prior = self._get("ingest", key)
            if prior:
                if prior["source"] != release.source or prior["residence"] != list(release.prior):
                    raise ValueError("conflicting release")
                return prior["scored"]
            if release.at > datetime.now(UTC):
                raise ValueError("unreleased outcome")
            last = self.db.execute("SELECT MAX(target) FROM events WHERE kind='ingest'").fetchone()[
                0
            ]
            if last and key <= last:
                raise ValueError("out of order release")
            if any(
                json.loads(body)["source"]["document"] == release.document
                for (body,) in self.db.execute("SELECT body FROM events WHERE kind='ingest'")
            ):
                raise ValueError("duplicate report document")
            keys = self.db.execute(
                "SELECT target,body FROM events WHERE kind='issue' AND target LIKE ? ORDER BY target",
                (previous + "/%",),
            ).fetchall()
            scored = []
            for case, payload in keys:
                original = json.loads(payload)
                if (
                    original["mode"] == "prospective"
                    and instant(original["recorded_at"]) >= release.at
                ):
                    raise ValueError("late lock")
                frozen = _checkpoint(original)
                value = release.prior[position(original["snapshot"]["state"])]
                result = score(frozen, value)
                self._append("score", case, {"source": release.source, "result": result})
                scored.append(case)
            self._append(
                "ingest",
                key,
                {"source": release.source, "residence": list(release.prior), "scored": scored},
            )
            return scored

    def lookup(self, key):
        original = self._get("issue", key)
        if not original:
            raise KeyError(key)
        settled = self._get("score", key)
        return {
            "case": key,
            **original,
            "status": "scored" if settled else "open",
            "settlement": settled,
        }

    def events(self):
        return list(_events(self.db))

    @staticmethod
    def audit_file(path):
        """Check a consistent view of an existing journal without initializing or repairing it."""
        path = Path(path)
        if not path.is_file() or not path.stat().st_size:
            raise ValueError("missing or empty journal")
        uri = path.resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as db:
            db.execute("BEGIN")
            if not _has_schema(db):
                raise ValueError("missing events table")
            return Ledger._audit(_events(db))

    def audit(self):
        return self._audit(_events(self.db))

    @staticmethod
    def _audit(events):
        try:
            return Ledger._verify_events(events)
        except (KeyError, TypeError, IndexError, AttributeError, OverflowError) as exc:
            raise ValueError("invalid journal record") from exc

    @staticmethod
    def _verify_events(events):
        prev = GENESIS
        issued = {}
        scores = set()
        batch = {}
        documents = set()
        last = ""
        for seq, event in enumerate(events, 1):
            k, key, b = event["kind"], event["key"], event["body"]
            if (
                event["seq"] != seq
                or event["parent"] != prev
                or digest([prev, k, key, b]) != event["id"]
            ):
                raise ValueError("event chain changed")
            prev = event["id"]
            if k == "issue":
                if batch:
                    raise ValueError("incomplete ingestion")
                _, data = _check_issue(b)
                if key != target(data) or key in issued:
                    raise ValueError("wrong original")
                if (date.fromisoformat(data["origin"]["week"]) + WEEK).isoformat() <= last:
                    raise ValueError("issue after outcome")
                issued[key] = b
            elif k == "score":
                if key not in issued or key in scores:
                    raise ValueError("unmatched score")
                batch[key] = b
                scores.add(key)
            elif k == "ingest":
                source = b["source"]
                prefix = (_source_week(source) - WEEK).isoformat() + "/"
                pending = sorted(case for case in issued if case.startswith(prefix))
                if (
                    key <= last
                    or set(b) != {"source", "scored", "residence"}
                    or b["scored"] != pending
                    or list(batch) != pending
                    or source["week"] != key
                    or source["document"] in documents
                ):
                    raise ValueError("ingestion mismatch")
                counts = b["residence"]
                if not isinstance(counts, list) or len(counts) != len(STATES):
                    raise ValueError("invalid residence panel")
                for value in counts:
                    integer(value, "residence", 0, 10**8)
                released = instant(source["released_at"])
                for case in pending:
                    original = issued[case]
                    if (
                        original["mode"] == "prospective"
                        and instant(original["recorded_at"]) >= released
                    ):
                        raise ValueError("late lock")
                    value = counts[position(original["snapshot"]["state"])]
                    expected = {"source": source, "result": score(_checkpoint(original), value)}
                    if canonical(batch[case]) != canonical(expected):
                        raise ValueError("score mismatch")
                batch.clear()
                documents.add(source["document"])
                last = key
            else:
                raise ValueError("unknown event")
        if batch:
            raise ValueError("incomplete ingestion")
        return {
            "head": prev,
            "locked": len(issued),
            "scored": len(scores),
            "open": sorted(set(issued) - set(scores)),
            "ingested": len(documents),
        }


def cycle(when, state, world=_DEFAULT_WORLD, *, path=":memory:", directory=DATA, through=None):
    """Lock at the last visible vintage and consume at most its exact next release."""
    from .archive import as_of

    snapshot = issue(as_of(when, directory=directory), state, world)
    week = date.fromisoformat(snapshot.thaw()["origin"]["week"])
    with Ledger(path) as book:
        book.register(snapshot)
        for r in releases(through=through, directory=directory):
            if r.week <= week:
                continue
            if r.week == week + WEEK:
                book.ingest(r)
            break
        receipt = book.lookup(target(snapshot.thaw()))
        receipt["audit"] = book.audit()
        receipt["order"] = [e["kind"] for e in book.events()]
        return receipt
