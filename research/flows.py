"""Rebuild state routing counts from two Census tables. Run as python -m research.flows."""

import argparse
import csv
from collections import Counter
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

from worldbranch.geo import FIPS, STATES

SHA = {
    "2015": "f98b113197b8426fdf707bbffc219a27ae55842222bc67932210c9fe8fc47610",
    "2020": "1dbf52bede8af185ec487e193903e19332c9633cbb3da689afcc382fef7317ee",
    "2020b": "591b4ab24c598dde6023cc372f2718d0d50b7076b99e1ec51ff70d5500003517",
}


def matrix(book, directory, mirror=False):
    import openpyxl

    year = book[:4]
    table = "table2" if book.endswith("b") else "table1"
    url = (
        f"https://www2.census.gov/programs-surveys/demo/tables/metro-micro/"
        f"{year}/commuting-flows-{year}/{table}.xlsx"
    )
    if mirror:
        url = (
            "https://raw.githubusercontent.com/LukeJamesMiller/SubstanceNet/"
            "3161cad39e7e9b9e1ace96d50b6f2eb5414ba65b/snapshots/first-2025-12/"
            f"row_55/{year}_{table}.xlsx"
        )
    path = directory / f"{book}.xlsx"
    if not path.exists():
        with urlopen(url, timeout=90) as response:
            payload = response.read()
        if sha256(payload).hexdigest() != SHA[book]:
            raise ValueError(f"unexpected workbook {url}")
        path.write_bytes(payload)
    if sha256(path.read_bytes()).hexdigest() != SHA[book]:
        raise ValueError(f"unexpected bytes in {path}")
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    counts = Counter()
    for row in workbook.active.iter_rows(min_col=1, max_col=9, values_only=True):
        if not str(row[0]).isdigit() or not str(row[4]).isdigit():
            continue
        home, work = FIPS.get(int(row[0])), FIPS.get(int(row[4]))
        if home in STATES and work in STATES:
            if not isinstance(row[8], int) or row[8] < 0:
                raise ValueError(row)
            counts[work, home] += row[8]
    workbook.close()
    print(book, len(counts), sum(counts.values()), "workers")
    if any(counts[s, s] <= 0 for s in STATES):
        raise ValueError("missing diagonal")
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--mirror", action="store_true")
    args = parser.parse_args()
    args.cache.mkdir(parents=True, exist_ok=True)
    old, new, check = (matrix(b, args.cache, args.mirror) for b in SHA)
    if new != check:
        raise ValueError("the two sorts of the 2016–20 table disagree")
    with args.output.open("x", newline="", encoding="utf8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["work", "home", "workers_2015", "workers_2020"])
        for pair in sorted(old.keys() | new.keys()):
            writer.writerow([*pair, old[pair], new[pair]])


if __name__ == "__main__":
    main()
