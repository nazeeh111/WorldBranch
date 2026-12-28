"""Aggregate published county-pair margins as a diagnostic scale, retaining integer squares."""

import argparse
import csv
from collections import Counter
from hashlib import sha256
from pathlib import Path

from worldbranch.geo import FIPS, STATES
from worldbranch.world import flows, position

from .flows import SHA


def aggregate(path, label):
    import openpyxl

    if sha256(path.read_bytes()).hexdigest() != SHA[label]:
        raise ValueError("workbook hash changed")
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    count, workers, squares, total = Counter(), Counter(), Counter(), Counter()
    source = flows()[2 if label.startswith("2020") else 1]
    found = False
    try:
        for row in wb.active.iter_rows(min_col=1, max_col=10, values_only=True):
            if str(row[9]).strip() == "Margin of Error":
                found = True
            if not str(row[0]).isdigit() or not str(row[4]).isdigit():
                continue
            home, work = FIPS.get(int(row[0])), FIPS.get(int(row[4]))
            if home not in STATES or work not in STATES:
                continue
            if not found or type(row[9]) is not int or row[9] < 0:
                raise ValueError((label, row))
            pair = work, home
            count[pair] += 1
            workers[pair] += row[8]
            squares[pair] += row[9] ** 2
            total[pair] += row[9]
    finally:
        wb.close()
    for a in STATES:
        for b in STATES:
            if source[position(a)][position(b)] != workers[a, b]:
                raise ValueError((label, a, b, "worker count mismatch"))
    print(label, len(workers), sum(count.values()), sum(workers.values()), flush=True)
    return {pair: (count[pair], squares[pair], total[pair]) for pair in workers}


def publish(cache, output):
    recent = aggregate(cache / "2020.xlsx", "2020")
    if recent != aggregate(cache / "2020b.xlsx", "2020b"):
        raise ValueError("the two geographic sorts differ")
    old = aggregate(cache / "2015.xlsx", "2015")
    with output.open("x", encoding="utf8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(
            [
                "work",
                "home",
                "pairs_2020",
                "sumsq_2020",
                "sum_2020",
                "pairs_2015",
                "sumsq_2015",
                "sum_2015",
            ]
        )
        for pair in sorted(recent.keys() | old.keys()):
            w.writerow([*pair, *recent.get(pair, (0, 0, 0)), *old.get(pair, (0, 0, 0))])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    publish(args.cache, args.output)
