"""Write-once original forecasts, followed by score then ingest in one SQLite transaction."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone

from .archive import WEEK, Release, instant, releases, stamp
from .decision import issue, score, verify
from .engine import Checkpoint, canonical, digest
from .geo import DATA
from .world import World, position

GENESIS = "0" * 64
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


class Ledger:
    """An auditable ordering, not a substitute for an external timestamp or a backup."""

    def __init__(self, path=":memory:"):
        self.db = sqlite3.connect(path, isolation_level=None, timeout=20)
        try:
            tables = {
                r[0] for r in self.db.execute("SELECT name FROM sqlite_master WHERE type='table'")
            }
            if tables and tables != {"events"}:
                raise ValueError("refusing an unrelated database")
            if tables:
                if [r[1] for r in self.db.execute("PRAGMA table_info(events)")] != [
                    "seq",
                    "kind",
                    "target",
                    "body",
                    "parent",
                    "id",
                ]:
                    raise ValueError("unrecognized event schema")
                self.audit()
            self.db.executescript(SCHEMA)
        except Exception:
            self.db.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.db.close()

    @contextmanager
    def _write(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.commit()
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
        self.db.execute(
            "INSERT INTO events(kind,target,body,parent,id) VALUES (?,?,?,?,?)",
            (kind, key, canonical(body), parent, event),
        )
        return event

    def register(self, snapshot: Checkpoint, *, prospective=False):
        data = verify(snapshot)
        key = target(data)
        kind = "prospective" if prospective else "reconstruction"
        with self._write():
            prev = self._get("issue", key)
            if prev:
                if prev["forecast_id"] != snapshot.id or prev["mode"] != kind:
                    raise ValueError("original already locked for this state and week")
                return prev
            now = datetime.now(timezone.utc)
            if instant(data["origin"]["released_at"]) > now:
                raise ValueError("origin in the future")
            week = date.fromisoformat(data["origin"]["week"])
            if self._get("ingest", (week + WEEK).isoformat()):
                raise ValueError("outcome already ingested")
            if prospective:
                # Conservative close before Wednesday of the next reporting window.
                if now.date() >= week + timedelta(days=11):
                    raise ValueError("prospective registration window closed")
            record = {
                "mode": kind,
                "recorded_at": stamp(now),
                "forecast_id": snapshot.id,
                "snapshot": data,
            }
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
            if release.at > datetime.now(timezone.utc):
                raise ValueError("unreleased outcome")
            last = self.db.execute("SELECT MAX(target) FROM events WHERE kind='ingest'").fetchone()[
                0
            ]
            if last and key <= last:
                raise ValueError("out of order release")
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
        return [
            {"seq": s, "kind": k, "key": t, "body": json.loads(b), "parent": p, "id": i}
            for s, k, t, b, p, i in self.db.execute("SELECT * FROM events ORDER BY seq")
        ]

    def audit(self):
        prev = GENESIS
        issued = {}
        scores = {}
        seen = set()
        for event in self.events():
            k, key, b = event["kind"], event["key"], event["body"]
            if event["parent"] != prev or digest([prev, k, key, b]) != event["id"]:
                raise ValueError("event chain changed")
            prev = event["id"]
            if k == "issue":
                data = verify(_checkpoint(b))
                if key != target(data) or key in issued:
                    raise ValueError("wrong original")
                if (date.fromisoformat(data["origin"]["week"]) + WEEK).isoformat() in seen:
                    raise ValueError("issue after outcome")
                issued[key] = b
            elif k == "score":
                if key not in issued or key in scores:
                    raise ValueError("unmatched score")
                if b["result"] != score(_checkpoint(issued[key]), b["result"]["observed"]):
                    raise ValueError("score mismatch")
                scores[key] = b
            elif k == "ingest":
                prefix = (date.fromisoformat(key) - WEEK).isoformat() + "/"
                pending = sorted(case for case in issued if case.startswith(prefix))
                if key in seen or b["scored"] != pending or b["source"]["week"] != key:
                    raise ValueError("ingestion mismatch")
                for case in pending:
                    if case not in scores or scores[case]["source"] != b["source"]:
                        raise ValueError("ingested without scoring")
                    if (
                        scores[case]["result"]["observed"]
                        != b["residence"][position(case.split("/")[1])]
                    ):
                        raise ValueError("outcome differs from release")
                seen.add(key)
            else:
                raise ValueError("unknown event")
        if any(r["source"]["week"] not in seen for r in scores.values()):
            raise ValueError("incomplete ingestion")
        return {
            "head": prev,
            "locked": len(issued),
            "scored": len(scores),
            "open": sorted(set(issued) - set(scores)),
            "ingested": len(seen),
        }


def cycle(when, state, world=World(), *, path=":memory:", directory=DATA, through=None):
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
