"""Read both printed tables of one DOL weekly claims report and reconcile national totals."""

from __future__ import annotations

import csv
import io
import re
from datetime import datetime
from hashlib import sha256
from pathlib import Path

from .archive import Release
from .geo import NAMES, STATES


def text_from_pdf(path):
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise ValueError("reading PDFs needs pypdf or supply a .txt transcript") from exc

    reader = PdfReader(path)
    return "\n".join(p.extract_text(extraction_mode="layout") for p in reader.pages)


# Match a jurisdiction only when the complete name agrees after removing
# horizontal whitespace. The layout renderer can split a word into runs
# ("District of Columbi  a" on the September 19, 2024 release).
_NAMES = {"".join(name.split()).casefold(): name for name in NAMES.values()}
_ROW_NAME = re.compile(r"(?m)^([ \t]*)([A-Za-z][A-Za-z \t]*?)(?=[ \t]*(?:\*|\d|$))")


def _repair_names(block):
    def repair(match):
        key = "".join(match[2].split()).casefold()
        return match[1] + _NAMES.get(key, match[2])

    return _ROW_NAME.sub(repair, block)


def aligned(block, width):
    # Some PDF writers paint the name column separately. Only zip columns if
    # every jurisdiction occurs in the expected order and the lengths agree.
    block = _repair_names(block)
    lines = block.splitlines()
    names = [s.strip() for s in lines if s.strip().strip("*").strip() in NAMES.values()]
    if names:
        rows = [
            line
            for line in lines
            if len(line.split()) == width and re.fullmatch(r"[-+0-9,.\s]+", line)
        ]
        if [s.strip("*").strip() for s in names] != list(NAMES.values()) or len(names) != len(rows):
            raise ValueError(("ambiguous columns", len(names), len(rows)))
        return "\n".join(a + " " + b for a, b in zip(names, rows))
    return block


def parse(text):
    text = text.replace("−", "-").replace("\u00a0", " ")
    match = re.search(
        r"8\s*:\s*30\s*A\.?M\.?\s*\(Eastern\)\s*(?:\w+day),\s*([A-Za-z]+ +\d{1,2}, *\d{4})",
        text,
        re.I,
    )
    if not match:
        raise ValueError("missing embargo timestamp")
    released = datetime.strptime(re.sub(", *", ", ", match[1]), "%B %d, %Y").date()
    m = re.search(r"In the week ending\s+(\w+)\s+(\d{1,2})\b", text, re.I)
    if not m:
        raise ValueError("missing reference week")
    month = datetime.strptime(m[1], "%B").month
    week = released.replace(
        year=released.year - (month > released.month), month=month, day=int(m[2])
    )
    if week.weekday() != 5 or (released - week).days not in {4, 5, 6}:
        raise ValueError((released, week, "unexpected lag"))
    # A second table on page 7 gives the prior-week count, now on a residence basis.
    # Count only numeric rows under the correct headings, with or without estimate marks.
    heading = re.search(r"Advance\s+State\s+Claims\s*-\s*Not\s+Seasonally\s+Adjusted", text, re.I)
    if not heading:
        raise ValueError("advance table missing")
    body = text[heading.end() :]
    totals = re.search(r"U\.?S\.?\s+Total\s+([\d,]+)\s+([\d,]+)", body, re.I)
    if not totals:
        raise ValueError("US totals missing")
    expected = tuple(int(n.replace(",", "")) for n in totals.groups())
    first, second = aligned(body[: totals.start()], 6), aligned(body[totals.end() :], 12)
    rows = []
    for state, name in NAMES.items():
        key = r"(?im)^\s*" + r"\s+".join(name.split())
        a = re.search(key + r"\s*(\*{0,2})\s*([\d,]+)\s+([\d,]+)\s+([-+\d,]+)", first)
        b = re.search(key + r"\s*(\*{0,2})\s+([\d,]+)(\*{0,2})\s+[-+\d,]+\s+[-+\d,]+", second)
        if not (a and b):
            raise ValueError((name, "missing row", bool(a), bool(b)))
        now, last, delta, check = (int(n.replace(",", "")) for n in (*a.groups()[1:], b[2]))
        if last != check or now - last != delta:
            raise ValueError((name, now, last, delta, check))
        rows.append((state, now, last, len(a[1]), len(b[1] + b[3])))
    actual = tuple(sum(row[i] for row in rows) for i in [1, 2])
    if actual != expected:
        raise ValueError((actual, expected, "national totals disagree"))
    return released, week, expected, rows


def formatted(rows):
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerows(rows)
    return buf.getvalue()


def read_next(path: Path):
    """Parse a file named for its eight-digit DOL document number without publishing anything."""
    path = Path(path)
    if path.suffix not in (".txt", ".pdf") or not re.fullmatch(r"[0-9]{8}", path.stem):
        raise ValueError("name the report with its document number and .pdf or .txt")
    text = text_from_pdf(path) if path.suffix == ".pdf" else path.read_text(encoding="utf8")
    day, week, totals, rows = parse(text)
    raw = formatted((path.stem, *row) for row in rows).encode()
    fingerprint = sha256(raw).hexdigest()
    by_state = {s: values for s, *values in rows}
    release = Release(day, week, path.stem, fingerprint, *zip(*(by_state[s] for s in STATES)))
    manifest = formatted([(day, week, path.stem, *totals, fingerprint)]).encode()
    return release, manifest, raw
