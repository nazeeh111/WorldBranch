"""A positioned PDF may introduce spaces inside a printed state name."""

import csv
import unittest

from worldbranch.dol import _repair_names, parse
from worldbranch.geo import DATA, NAMES


def report():
    """Render only aggregate columns from both 20241951 tables."""
    with (DATA / "claims.csv").open() as f:
        cells = [r for r in csv.DictReader(f) if r["document"] == "20241951"]
    lines = [
        "8:30 A.M. (Eastern) Thursday, September 19, 2024",
        "In the week ending September 14, the initial claims total was released.",
        "Advance State Claims - Not Seasonally Adjusted",
    ]
    later = []
    x = y = 0
    for r in cells:
        name = NAMES[r["state"]]
        a, b = int(r["advance"]), int(r["prior"])
        x, y = x + a, y + b
        mark1, mark2 = "*" * int(r["stars"]), "*" * int(r["prior_stars"])
        lines.append(f"{name}{mark1} {a:,} {b:,} {a - b:,} 0 0 0")
        later.append(f"{name} {b:,}{mark2} 0 0 0 0 0 0 0 0 0 0 0")
    return "\n".join([*lines, f"US Total {x:,} {y:,}", *later])


class ReportLayout(unittest.TestCase):
    def test_september_2024_pdf(self):
        raw = report()
        split = raw.replace("District of Columbia", "District of Columbi  a", 1)
        result = parse(split)
        self.assertEqual(result, parse(raw))
        self.assertEqual(next(row for row in result[-1] if row[0] == "DC")[1:3], (488, 481))
        self.assertEqual(len(result[-1]), 53)

    def test_only_known_full_names(self):
        for name in NAMES.values():
            broken = " \t".join(name)
            text = f"  {broken}**  1,234 1,233 1"
            self.assertEqual(_repair_names(text), f"  {name}**  1,234 1,233 1")
            self.assertEqual(_repair_names(broken), name)
        for raw in ["District of Colomba", "New Jersey Office", "Williams", "D C", "1 2,34 5"]:
            self.assertEqual(_repair_names(raw), raw)
        self.assertEqual(_repair_names("New\nY ork 44"), "New\nY ork 44")

    def test_bad_rows_still_fail(self):
        raw = report().replace("District of Columbia", "District of Columbi  a")
        for bad in [
            raw.replace("Columbi  a", "Columbi  b", 1),
            raw.replace("488 481 7", "489 481 7"),
            raw.replace("488 481 7", "489 481 8"),
            raw.replace("Columbi  a 481", "Columbi  a 482"),
        ]:
            self.assertNotEqual(bad, raw)
            with self.assertRaises(ValueError):
                parse(bad)


if __name__ == "__main__":
    unittest.main()
