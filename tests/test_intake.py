"""A model can be reissued only on the same prefix. A later report needs its original."""

import json
import unittest
from pathlib import Path
from unittest.mock import patch

from worldbranch import History, as_of, issue, score
from worldbranch.engine import canonical
from worldbranch.intake import plan

ROOT = Path(__file__).resolve().parents[1]


def lock(day="2026-07-02"):
    frozen = issue(as_of(day), "WA")
    return canonical({"forecast_id": frozen.id, "snapshot": frozen.thaw()})


class NextReport(unittest.TestCase):
    def test_clock(self):
        raw = lock()
        calls = []

        def judge(snapshot, observed):
            calls.append(("score", observed))
            return score(snapshot, observed)

        observe = History.observe

        def add(history, report):
            if report.document == "20261188":
                calls.append(("ingest", report.document))
            return observe(history, report)

        with (
            patch("worldbranch.intake.score", side_effect=judge),
            patch.object(History, "observe", add),
        ):
            result = plan(raw, "20261188")
        self.assertEqual(calls, [("score", 5671), ("ingest", "20261188")])
        record = json.loads(result["worldbranch-scores.json"])
        self.assertEqual(record["mode"], "reconstruction")
        self.assertEqual(record["scores"]["WA"]["observed"], 5671)
        self.assertEqual(record["head"], json.loads(raw)["forecast_id"])
        self.assertEqual(result, plan(raw, "20261188"))
        self.assertEqual(
            json.loads(result["worldbranch-ready.json"])["new_origin"], as_of("2026-07-09").id
        )
        self.assertEqual(len(result["claims.csv"].splitlines()), 1 + 125 * 53)

    def test_original_precedes_report_access(self):
        corrupted = json.loads(lock())
        corrupted["snapshot"]["advance"] += 1
        with patch(
            "worldbranch.intake.read_next", side_effect=AssertionError("opened before verification")
        ):
            with self.assertRaisesRegex(ValueError, "digest"):
                plan(canonical(corrupted), "20261188.txt")
        with self.assertRaisesRegex(ValueError, "not the next release"):
            plan(lock(), "20261132")

    def test_gap_and_locks(self):
        with self.assertRaisesRegex(ValueError, "exact report"):
            plan(lock("2025-09-25"), "20251509")
        cohort = (ROOT / "results/open-2026-12-23.jsonl").read_text()
        with self.assertRaisesRegex(ValueError, "not the next release"):
            plan(cohort, "20261898")
        with self.assertRaisesRegex(ValueError, "incomplete cohort"):
            plan("\n".join(cohort.splitlines()[:-1]), "20261898")

    def test_failed_score_stops_update(self):
        raw = lock()
        observe = History.observe

        def guard(history, report):
            if report.document == "20261188":
                raise AssertionError("the outcome became visible after a failed score")
            return observe(history, report)

        with (
            patch("worldbranch.intake.score", side_effect=ArithmeticError("test")),
            patch.object(History, "observe", guard),
        ):
            with self.assertRaises(ArithmeticError):
                plan(raw, "20261188")
