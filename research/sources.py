"""Check a local collection of original federal releases against dated evidence.

No requests are made by this module. With --extract the parser sees only PDF
bytes, then the extracted table digest and national totals are checked against
the release manifest.
"""

from __future__ import annotations

import argparse
import csv
import re
from hashlib import sha256
from pathlib import Path

from worldbranch.dol import read_next
from worldbranch.geo import DATA, document_url

INDEX = Path(__file__).resolve().parents[1] / "results" / "report-files.csv"
FIELDS = ("document", "release", "week", "url", "pages", "bytes", "pdf_sha256", "table_sha256")


def _read(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def sources(index=INDEX):
    raw = _read(index)
    ledger = _read(DATA / "releases.csv")
    if not ledger or len(raw) != len(ledger):
        raise ValueError("source index and release ledger differ in length")
    seen = set()
    for info, record in zip(raw, ledger, strict=True):
        doc = record["document"]
        if (
            tuple(info) != FIELDS
            or not re.fullmatch(r"[0-9]{8}", doc)
            or any(info[k] != record[k] for k in ("release", "week", "document", "table_sha256"))
            or info["url"] != document_url(doc)
            or not re.fullmatch(r"[0-9a-f]{64}", info["pdf_sha256"] or "")
            or info["pdf_sha256"] in seen
            or not re.fullmatch(r"[1-9][0-9]{0,8}", info["bytes"] or "")
            or not re.fullmatch(r"[1-9][0-9]{0,3}", info["pages"] or "")
        ):
            raise ValueError(f"inconsistent source index at {doc}")
        seen.add(info["pdf_sha256"])
    return raw


def check(path, info, *, extract=False):
    """Always verify bytes before parsing. Never replace or rewrite a PDF."""
    if path.stat().st_size != int(info["bytes"]):
        raise ValueError("file size changed")
    if sha256(path.read_bytes()).hexdigest() != info["pdf_sha256"]:
        raise ValueError("file digest changed")
    if extract:
        from pypdf import PdfReader

        if len(PdfReader(path).pages) != int(info["pages"]):
            raise ValueError("page count changed")
        release, _, raw = read_next(path)
        if (
            release.released.isoformat() != info["release"]
            or release.week.isoformat() != info["week"]
            or sha256(raw).hexdigest() != info["table_sha256"]
        ):
            raise ValueError("extracted date, reference week or table changed")


def verify(directory, *, documents=(), extract=False):
    entries = {row["document"]: row for row in sources()}
    selected = list(documents) or list(entries)
    if set(selected) - entries.keys() or len(selected) != len(set(selected)):
        raise ValueError("use distinct document numbers from the release ledger")
    failures = []
    for doc in selected:
        target = directory / (doc + ".pdf")
        try:
            check(target, entries[doc], extract=extract)
        except FileNotFoundError:
            failures.append(f"{doc} missing")
        except (OSError, ValueError) as e:
            failures.append(f"{doc} {e}")
    if failures:
        raise ValueError(f"{len(failures)} of {len(selected)} failed\n" + "\n".join(failures))
    return len(selected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="local files named by document number")
    parser.add_argument("documents", nargs="*", help="optional eight-digit document numbers")
    parser.add_argument(
        "--extract", action="store_true", help="also parse and reconcile both tables"
    )
    args = parser.parse_args()
    try:
        n = verify(args.directory, documents=args.documents, extract=args.extract)
    except (ValueError, ImportError) as exc:
        parser.error(str(exc))
    print(
        f"Verified {n} original PDFs"
        + (" and their tables." if args.extract else " by size and SHA-256.")
    )


if __name__ == "__main__":
    main()
