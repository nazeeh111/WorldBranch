"""Read the original release PDFs (or line-oriented text), reconciling both state tables."""

from __future__ import annotations

import argparse
import csv
import re
from datetime import timedelta
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

from worldbranch.dol import formatted, parse, text_from_pdf
from worldbranch.geo import document_url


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
