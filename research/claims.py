"""Read the original release PDFs (or line-oriented text), reconciling both state tables."""

from __future__ import annotations

import argparse
import csv
import io
import re
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

from worldbranch.geo import NAMES, document_url


def text_from_pdf(path):
    from pypdf import PdfReader

    reader = PdfReader(path)
    return "\n".join(p.extract_text(extraction_mode="layout") for p in reader.pages)


def aligned(block, width):
    # Some PDF writers paint the name column separately. Only zip columns if
    # every jurisdiction occurs in the expected order and the lengths agree.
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


def build(paths, loose=False):
    batch = []
    for path in paths:
        try:
            text = text_from_pdf(path) if path.suffix == ".pdf" else path.read_text(encoding="utf8")
            released, week, totals, rows = parse(text)
            batch.append((released, week, path.stem, totals, rows))
        except Exception as e:
            if not loose:
                raise
            print(path.name, str(e))
    index, values = [], []
    for released, week, doc, totals, rows in sorted(batch):
        if index and index[-1][1] == week:
            raise ValueError((doc, week, "duplicate vintage"))
        payload = [(doc, *row) for row in rows]
        digest = sha256(formatted(payload).encode()).hexdigest()
        index.append((released, week, doc, *totals, digest))
        values.extend(payload)
    print(len(index), "reports", len(values), "state rows")
    for x, y in zip(index, index[1:]):
        if y[1] - x[1] != timedelta(days=7):
            print("gap: weeks ending", x[1], y[1])
    return {
        "releases.csv": formatted(
            [("release", "week", "document", "us_advance", "us_prior", "table_sha256"), *index]
        ),
        "claims.csv": formatted(
            [("document", "state", "advance", "prior", "stars", "prior_stars"), *values]
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--manifest", type=Path, help="fetch missing public DOL PDFs from this release index"
    )
    parser.add_argument("--text", action="store_true", help="parse extracted lines instead")
    parser.add_argument(
        "--diagnose", action="store_true", help="report failures without writing tables"
    )
    args = parser.parse_args()
    args.cache.mkdir(parents=True, exist_ok=True)
    suffix = ".txt" if args.text else ".pdf"
    if args.manifest:
        with args.manifest.open() as f:
            ids = [r["document"] for r in csv.DictReader(f)]
        paths = []
        for doc in ids:
            if not re.fullmatch("[a-zA-Z0-9_-]+", doc):
                raise ValueError(doc)
            path = args.cache / (doc + suffix)
            if not path.exists() and not args.text:
                with urlopen(document_url(doc), timeout=60) as r:
                    blob = r.read()
                if not blob.startswith(b"%PDF"):
                    raise ValueError(doc)
                path.write_bytes(blob)
            paths.append(path)
    else:
        paths = sorted(args.cache.glob("*" + suffix))
    if not paths:
        parser.error("no release files")
    tables = build(paths, args.diagnose)
    if not args.diagnose:
        args.output.mkdir(parents=True, exist_ok=True)
        for name, payload in tables.items():
            with (args.output / name).open("x", encoding="utf8", newline="") as f:
                f.write(payload)


if __name__ == "__main__":
    main()
