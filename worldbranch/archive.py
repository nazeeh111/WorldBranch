"""Stream first-release tables. Observation week and publication time are different keys."""

from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from hashlib import sha256
from pathlib import Path
from typing import Iterator
from zoneinfo import ZoneInfo

from .engine import digest, integer
from .geo import DATA, NAMES, STATES, document_url

EASTERN = ZoneInfo("America/New_York")
WEEK = timedelta(days=7)


def instant(value: date | datetime | str) -> datetime:
    """An ISO date means the close of that Eastern day. Clock times must be offset aware."""
    if isinstance(value, str):
        value = date.fromisoformat(value) if len(value) == 10 else datetime.fromisoformat(value)
    if isinstance(value, datetime):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("supply an offset on a time")
        return value.astimezone(timezone.utc)
    if not isinstance(value, date):
        raise ValueError("expected date or timestamp")
    return datetime.combine(value, time.max, EASTERN).astimezone(timezone.utc)


def stamp(dt: datetime):
    return instant(dt).isoformat(timespec="seconds").replace("+00:00", "Z")


@dataclass(frozen=True)
class Release:
    released: date
    week: date
    document: str
    table_sha256: str
    advance: tuple[int, ...]
    prior: tuple[int, ...]
    stars: tuple[int, ...]
    prior_stars: tuple[int, ...]

    def __post_init__(self):
        if self.week.weekday() != 5 or (self.released - self.week).days not in (4, 5, 6):
            raise ValueError("invalid reporting calendar")
        if not re.fullmatch(r"\d{8}", self.document) or not re.fullmatch(
            "[a-f0-9]{64}", self.table_sha256
        ):
            raise ValueError("invalid release identity")
        for vector, lim in [
            (self.advance, 10**8),
            (self.prior, 10**8),
            (self.stars, 2),
            (self.prior_stars, 2),
        ]:
            if not isinstance(vector, tuple) or len(vector) != len(STATES):
                raise ValueError("invalid state panel")
            for n in vector:
                integer(n, "table value", 0, lim)

    @property
    def at(self) -> datetime:
        return datetime.combine(self.released, time(8, 30), EASTERN).astimezone(timezone.utc)

    @property
    def source(self):
        return {
            "released_at": stamp(self.at),
            "week": self.week.isoformat(),
            "document": self.document,
            "url": document_url(self.document),
            "table": self.table_sha256,
        }


def releases(through=None, directory: Path = DATA) -> Iterator[Release]:
    """Validate tables as they become visible. Do not parse future outcome rows."""
    cutoff = instant(through) if through is not None else None
    directory = Path(directory)
    _check_publication(directory)
    with (
        (directory / "releases.csv").open(encoding="utf8") as index,
        (directory / "claims.csv").open(encoding="utf8") as data,
    ):
        yield from _records(index, data, cutoff)


def _check_publication(directory):
    receipt = directory / "worldbranch-scores.json"
    marker = directory / "worldbranch-ready.json"
    if not receipt.exists() and not marker.exists():
        return
    if not marker.is_file():
        raise ValueError("incomplete archive, resume the original advance command")
    checks = json.loads(marker.read_text(encoding="utf8"))["sha256"]
    for name in ("worldbranch-scores.json", "claims.csv", "releases.csv"):
        path = directory / name
        if not path.is_file() or sha256(path.read_bytes()).hexdigest() != checks[name]:
            raise ValueError("publication member missing or changed: " + name)


def _records(index, data, cutoff):
    seen = set()
    last = None
    if data.readline().strip() != "document,state,advance,prior,stars,prior_stars":
        raise ValueError("invalid claims header")
    for record in csv.DictReader(index):
        released = date.fromisoformat(record["release"])
        if cutoff and datetime.combine(released, time(8, 30), EASTERN) > cutoff:
            return
        week = date.fromisoformat(record["week"])
        doc = record["document"]
        if doc in seen or (last and week <= last):
            raise ValueError(f"duplicate or unordered release {doc}")
        seen.add(doc)
        last = week
        chunk = [data.readline() for _ in NAMES]
        fingerprint = sha256("".join(chunk).encode()).hexdigest()
        if fingerprint != record["table_sha256"]:
            raise ValueError(f"table digest mismatch for {doc}")
        table = {}
        for state, row in zip(NAMES, csv.reader(chunk), strict=True):
            if row[:2] != [doc, state] or len(row) != 6:
                raise ValueError(f"misaligned {state} row for {doc}")
            table[state] = tuple(map(int, row[2:]))
            if min(table[state]) < 0 or max(table[state][2:]) > 2:
                raise ValueError("invalid counts or estimate markers")
        for i, key in enumerate(("us_advance", "us_prior")):
            if sum(r[i] for r in table.values()) != int(record[key]):
                raise ValueError(f"{key} fails reconciliation")
        yield Release(released, week, doc, fingerprint, *zip(*(table[s] for s in STATES)))
    if data.readline():
        raise ValueError("claims outside the manifest")


@dataclass(frozen=True)
class Origin:
    """Only the observed prefix is available here. A missing release never gets a synthetic lag."""

    current: Release
    pairs: tuple[tuple[Release, Release], ...]

    def __post_init__(self):
        prior = None
        for a, b in self.pairs:
            if (
                a.week + WEEK != b.week
                or not a.at < b.at <= self.current.at
                or (prior and a.at <= prior)
            ):
                raise ValueError("misaligned training vintage")
            if b.at == self.current.at and b != self.current:
                raise ValueError("conflicting origin vintage")
            prior = a.at

    @property
    def id(self):
        return digest([self.current.source, [(a.source, b.source) for a, b in self.pairs]])

    @property
    def sources(self):
        unique = {x.document: x.source for pair in self.pairs for x in pair}
        unique[self.current.document] = self.current.source
        return list(unique.values())


class History:
    """Online training state. Append only after settling any outstanding target."""

    def __init__(self, lookback=26):
        self.lookback = integer(lookback, "lookback", 4, 104)
        self.last = None
        self.pairs = []

    def observe(self, report: Release):
        if self.last:
            if report.week <= self.last.week:
                raise ValueError("release already ingested or out of order")
            if report.week == self.last.week + WEEK:
                self.pairs.append((self.last, report))
                self.pairs = self.pairs[-self.lookback :]
        self.last = report

    def freeze(self):
        if not self.last or len(self.pairs) < 4:
            raise ValueError("need at least four released pairs")
        return Origin(self.last, tuple(self.pairs))


def as_of(when, lookback=26, directory=DATA) -> Origin:
    history = History(lookback)
    for report in releases(when, directory):
        history.observe(report)
    return history.freeze()
