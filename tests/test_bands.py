"""Verify the past-error calculations against the immutable original scores."""

import csv
import gzip
import json
import unittest
from collections import defaultdict
from pathlib import Path
from statistics import fmean

from worldbranch import as_of, bands, issue
from worldbranch.bands import correction, interval_loss
from worldbranch.geo import DATA

RESULTS = Path(__file__).resolve().parents[1] / "results"


class Intervals(unittest.TestCase):
    def test_rank_and_loss(self):
        self.assertEqual(correction([]), 0)
        self.assertEqual(correction([1, 2, 3]), 0)
        self.assertEqual(correction([1, 2, 3, 4]), 4)
        self.assertEqual(correction(range(1, 10)), 8)
        self.assertEqual(interval_loss(5, 8, 11), 33)
        self.assertEqual(interval_loss(5, 8, 1), 43)
        self.assertEqual(interval_loss(5, 8, 7), 3)

    def test_shifted_clock(self):
        result = bands("2025-01-08", "WA")
        before = bands("2025-01-08T13:29:59Z", "WA")
        after = bands("2025-01-08T13:30:00Z", "WA")
        self.assertEqual(result, after)
        self.assertNotEqual(result["day"], before["day"])
        self.assertEqual(result["last_used"]["released_at"], "2025-01-08T13:30:00Z")
        self.assertEqual(result["models"]["network"]["history"]["status"]["count"], 9)
        forecast = issue(as_of("2025-01-08"), "WA").thaw()["forecast"]
        self.assertEqual(result["models"]["network"]["raw"], [forecast["lo"], forecast["hi"]])
        with self.assertRaises(ValueError):
            bands("2024-04-04", "WA")

    def test_originals_and_clock(self):
        summary = json.loads((RESULTS / "bands.json").read_text())
        original = json.loads((DATA / "study.json").read_text())
        for model in ("network", "local"):
            for metric in ("covered", "width"):
                self.assertAlmostEqual(
                    summary["models"][model]["raw"]["all"][metric], original["main"][model][metric]
                )
        with (RESULTS / "chronology.csv").open() as file:
            chronology = {r["day"]: r for r in csv.DictReader(file)}
        self.assertEqual(len(chronology), len(summary["clocks"]))
        for row in summary["clocks"]:
            self.assertEqual(row["panel"], chronology[row["day"]]["panel"])
            self.assertLessEqual(row["last_used"]["released_at"][:10], row["day"])
        with gzip.open(RESULTS / "bands.csv.gz", "rt") as f:
            marked = [
                r
                for r in csv.DictReader(f)
                if r["quality"] == "marked" and r["rule"] == "status" and r["model"] == "network"
            ]
        self.assertEqual(len(marked), 55)
        days = defaultdict(list)
        for row in marked:
            days[row["day"]].append(row)
        n = 9
        for day, rows in sorted(days.items()):
            self.assertEqual({int(r["n"]) for r in rows}, {n})
            n += len(rows)
        self.assertEqual(len(days), 30)
        self.assertAlmostEqual(fmean(int(r["covered"]) for r in marked), 42 / 55)
