from __future__ import annotations

import csv
import gzip
import json
import unittest
from collections import Counter
from pathlib import Path
from statistics import fmean

from research.matched import trials
from worldbranch import World, as_of, issue

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"


class Artifacts(unittest.TestCase):
    def test_complete(self):
        study = json.loads((ROOT / "worldbranch/data/study.json").read_text())
        self.assertEqual(study["weeks"], 95)
        self.assertEqual(study["groups"]["marked"]["network"]["n"], 55)
        self.assertEqual(study["groups"]["zero"]["network"]["n"], 1)
        self.assertEqual(study["audit"]["picks"], study["audit"]["overlap"])
        self.assertEqual(study["audit"]["runs"], 3040)
        with (RESULTS / "chronology.csv").open() as file:
            records = list(csv.DictReader(file))
        self.assertEqual(
            [r["day"] for r in records if not r["outcome"]], ["2025-09-25", "2026-12-23"]
        )
        with gzip.open(RESULTS / "forecasts.csv.gz", "rt") as file:
            values = [r for r in csv.DictReader(file) if r["method"] == "network"]
        self.assertEqual(len(values), 4845)
        self.assertEqual(set(Counter(r["day"] for r in values).values()), {51})
        self.assertAlmostEqual(
            fmean((float(r["probability"]) - int(r["event"])) ** 2 for r in values),
            study["main"]["network"]["brier"],
        )
        self.assertAlmostEqual(
            fmean(float(r["cost"]) for r in values), study["main"]["network"]["cost"]
        )

    def test_finite_exchange(self):
        v = json.loads((RESULTS / "rewiring.json").read_text())
        self.assertEqual(v["n"], 4845)
        self.assertEqual(v["limits"]["0.1"], 0)
        for case in v["examples"]:
            self.assertNotEqual(case["gain_before"] > 0, case["gain_after"] > 0)
            self.assertEqual(case["gain_before"] > 0, case["one_less_gain"] > 0)
            for label in ("home", "work"):
                net = Counter()
                for cell in case["cells"]:
                    net[cell[label]] += cell["after"] - cell["before"]
                self.assertTrue(all(a == 0 for a in net.values()))

    def test_normalization(self):
        orig = as_of("2026-07-02")
        self.assertGreater(issue(orig, "WA", World(graph="acs15")).thaw()["forecast"]["gain"], 0)
        self.assertLess(
            issue(orig, "WA", World(graph="acs15", price_cents=803)).thaw()["forecast"]["gain"], 0
        )

    def test_same_budget(self):
        pairs = list(trials())
        self.assertEqual(len(pairs), 48)
        self.assertEqual(sum(len(r[k]) for _, r, _ in pairs for k in ("miro", "direct")), 192)
        audit = json.loads((RESULTS / "matched.json").read_text())
        original = json.loads((RESULTS / "voice-study.json").read_text())
        for key in ("decode_steps", "input_tokens"):
            self.assertEqual(audit["compute"][key], original["methods"]["miro"]["compute"][key])
        self.assertEqual(original["changed_action"], 0)

    def test_one_call_and_counterexamples(self):
        summary = json.loads((RESULTS / "matched.json").read_text())
        self.assertEqual(summary["methods"]["miro"], summary["methods"]["first"])
        v = summary["review"]
        self.assertEqual(v["second_equals_first"], {"direct": 38, "miro": 48, "padded": 37})
        self.assertEqual(v["first_compute"]["input_tokens"], 11524)
        self.assertEqual(v["new_padding_compute"]["calls"], 48)
        self.assertEqual(v["peer_vs_direct"]["absolute"], {"higher": 7, "same": 38, "lower": 3})
        self.assertEqual(v["peer_vs_direct"]["reserve"]["same"], 48)
        with (RESULTS / "matched.csv").open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 48 * 7)
        self.assertEqual(
            [dict(r, method="miro") for r in rows if r["method"] == "first"],
            [r for r in rows if r["method"] == "miro"],
        )
        for name in ("direct", "miro", "padded", "first"):
            self.assertEqual(v["positive_regret"][name], [["2026-11-05", "MD", 573.43]])

    def test_release_influence(self):
        v = json.loads((RESULTS / "pooling.json").read_text())
        self.assertEqual(v["after_switch"], {"helped": 14, "hurt": 7})
        self.assertAlmostEqual(
            sum(i["conditional_gain_on_report"] for i in v["changes"]) / v["n"],
            v["service_regret"]["acs20"] - v["service_regret"]["none"],
        )
        self.assertEqual([d for d, x in v["drop_one"].items() if x > 0], ["2025-06-12"])
        study = json.loads((ROOT / "worldbranch/data/study.json").read_text())
        self.assertEqual(sum(x > 0 for x in study["influence"]["drop_one"].values()), 4)
        self.assertGreater(study["paired"]["local"]["brier"]["lower"], 0)
        self.assertLess(study["paired"]["local"]["block_lengths"]["13"]["brier"]["lower"], 0)
