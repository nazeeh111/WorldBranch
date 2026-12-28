"""Check the matched follow-up against archived forecasts and recorded calls, offline."""

import csv
import gzip
import json
import unittest
from collections import defaultdict
from copy import deepcopy
from itertools import pairwise, product
from pathlib import Path
from statistics import fmean
from unittest.mock import Mock

from research.boundary_score import allocation, evidence, verified_lines
from research.margins import CachedModel, check, masked_messages, verify_control
from research.voices import PROFILES, questions
from worldbranch import History, Panel, World, releases
from worldbranch.archive import WEEK
from worldbranch.engine import digest
from worldbranch.geo import STATES

RESULTS = Path(__file__).resolve().parents[1] / "results"


def lines(name):
    return [json.loads(line) for line in (RESULTS / name).read_text().splitlines()]


class BoundaryCases(unittest.TestCase):
    def test_archived_control_prompts_and_charges(self):
        cases = lines("boundary-cases.jsonl")
        records = verified_lines(RESULTS / "boundary-calls.jsonl", cases)
        charges = []
        gaps = []
        for case in cases:
            row = records[case["release"], case["state"]]
            a, b = row["direct"]
            repeat, peer = row["miro"]
            control = row["masked"]
            charges.extend((a, b, repeat, peer, control))
            gap = peer["input_tokens"] - b["input_tokens"]
            gaps.append(gap)
            unavailable = "Peer forecast unavailable."
            for receipt, role, suffix in (
                (a, 0, unavailable),
                (b, 1, unavailable),
                (repeat, 0, unavailable),
                (peer, 1, f"Peer forecast {a['answer']}."),
                (control, 1, unavailable + " _" * gap),
            ):
                messages = [
                    {"role": "system", "content": PROFILES[role]},
                    {"role": "user", "content": case["prompt"] + "\n" + suffix},
                ]
                self.assertEqual(receipt["prompt"], digest(messages))
            self.assertEqual(peer["input_tokens"], control["input_tokens"])
        self.assertCountEqual(gaps, [4] * 38 + [5] * 8)
        report = json.loads((RESULTS / "boundary.json").read_text())
        self.assertEqual(len(charges), 230)
        self.assertEqual(report["completed_calls"], len(charges))
        for field in ("input_tokens", "decode_steps", "seconds"):
            self.assertAlmostEqual(report["inference"][field], sum(c[field] for c in charges))

    def test_matching_from_original_three_world_forecasts(self):
        # Only the three original forecasts enter the comparison. No outcomes are needed.
        original = defaultdict(lambda: defaultdict(list))
        with gzip.open(RESULTS / "forecasts.csv.gz", "rt") as source:
            for row in csv.DictReader(source):
                if row["method"] in ("network", "older", "half"):
                    original[row["day"]][row["state"]].append(float(row["gain"]))
        self.assertEqual(len(original), 95)
        cases = lines("boundary-cases.jsonl")
        expected = []
        history = History()
        for release in releases():
            history.observe(release)
            day = release.released.isoformat()
            if day not in original:
                continue
            decisions = original[day]
            self.assertEqual(decisions.keys(), set(STATES))
            self.assertTrue(all(len(gains) == 3 for gains in decisions.values()))
            sensitive = [s for s in STATES if len({g > 1e-9 for g in decisions[s]}) == 2]
            if not sensitive:
                continue
            panel = Panel(history.freeze())
            margins = {s: abs(fmean(decisions[s])) / panel.contract(s).block for s in STATES}
            controls = set(STATES) - set(sensitive)
            worlds = (World(), World(graph="acs15"), World(strength=0.5))
            shifts = [panel.move(w) for w in worlds]
            for state in sensitive:
                other = min(controls, key=lambda s: (abs(margins[s] - margins[state]), s))
                controls.remove(other)
                pair = 1 + len(expected) // 2
                for office, group in ((state, "sensitive"), (other, "stable")):
                    case = cases[len(expected)]
                    expected.append((pair, day, office, group))
                    self.assertEqual(case["panel"], panel.id)
                    self.assertAlmostEqual(case["screen_margin"], margins[office], places=9)
                    contract, counts, deltas = evidence(case["prompt"])
                    i = STATES.index(office)
                    self.assertEqual(contract, panel.contract(office))
                    self.assertEqual(counts, [round(x) for x in panel.local[i]])
                    self.assertEqual(deltas, [round(d[i], 1) for d in shifts])
                    self.assertIn(f"Advance by liable state {panel.advance[i]}.", case["prompt"])
        self.assertEqual(len(expected), 46)
        self.assertEqual(len({entry[1] for entry in expected}), 20)
        self.assertEqual(
            expected, [(x["pair"], x["release"], x["state"], x["group"]) for x in cases]
        )
        zero = next(x for x in cases if x["state"] == "ID" and x["release"] == "2026-10-01")
        self.assertIn("Advance by liable state 0.", zero["prompt"])


class InterviewReceipts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = list(questions())
        cls.logs = lines("interviews.jsonl")
        cls.controls = lines("padding.jsonl")

    def test_saved_prompts_and_length_controls(self):
        self.assertEqual(len(self.cases), 48)
        for case, row, control in zip(self.cases, self.logs, self.controls, strict=True):
            check(case, row)
            verify_control(case, row, control)
            prompt = case["prompt"] + "\nPeer forecast "
            gap = row["miro"][1]["input_tokens"] - row["direct"][1]["input_tokens"]
            masked = masked_messages(case, row)
            self.assertEqual(masked[0], {"role": "system", "content": PROFILES[1]})
            self.assertEqual(masked[1]["content"], prompt + "unavailable." + " _" * gap)
            self.assertEqual(control["prompt"], digest(masked))
            self.assertEqual(control["input_tokens"], row["miro"][1]["input_tokens"])

    def test_reject_corrupt_charges_answers_and_prompts_at_every_position(self):
        case = self.cases[0]
        invalid = {
            "input_tokens": [-1, 0, 0.5, True, 1025],
            "decode_steps": [-1, 0, 1.5, True, 9],
            "seconds": [-1, 1801, float("nan"), float("inf"), False, None],
            "answer": ["0000000", "９", "42.5", "-1", "", 1],
            "prompt": [self.logs[1]["direct"][0]["prompt"]],
        }
        for slot, (field, values) in product(range(5), invalid.items()):
            for value in values:
                row, control = deepcopy(self.logs[0]), self.controls[0].copy()
                calls = [*row["direct"], *row["miro"], control]
                calls[slot][field] = value
                with (
                    self.subTest(slot=slot, field=field, value=value),
                    self.assertRaises(ValueError),
                ):
                    check(case, row)
                    verify_control(case, row, control)

    def test_inconsistent_repeat_or_control(self):
        case = self.cases[0]
        row = deepcopy(self.logs[0])
        row["direct"][0]["answer"] = "0"
        with self.assertRaisesRegex(ValueError, "initial response"):
            check(case, row)
        for field in ("input_tokens", "decode_steps"):
            row = deepcopy(self.logs[0])
            row["miro"][0][field] += 1
            with self.assertRaises(ValueError):
                check(case, row)
        row = self.logs[0]
        wrong = {**self.controls[0], "input_tokens": row["direct"][1]["input_tokens"]}
        with self.assertRaises(ValueError):
            verify_control(case, row, wrong)
        for gap in (-1, 9):
            changed = deepcopy(row)
            changed["miro"][1]["input_tokens"] = changed["direct"][1]["input_tokens"] + gap
            with self.assertRaises(ValueError):
                masked_messages(case, changed)

    def test_resume_validates_before_reuse_without_retry(self):
        local, path = Mock(), Mock(spec=Path)
        saved = path.with_suffix.return_value
        saved.exists.return_value = True
        msgs = masked_messages(self.cases[0], self.logs[0])
        for receipt in (self.controls[0], {**self.controls[0], "seconds": -1}, self.controls[1]):
            saved.read_text.return_value = json.dumps(receipt)
            cached = CachedModel(local, path)
            if receipt == self.controls[0]:
                self.assertEqual(cached(msgs), receipt["answer"])
            else:
                with self.assertRaises(ValueError):
                    cached(msgs)
                self.assertFalse(cached.calls)
        saved.open.assert_not_called()
        local.assert_not_called()

    def test_invalid_new_receipt_is_never_saved(self):
        local, path = Mock(), Mock(spec=Path)
        path.with_suffix.return_value.exists.return_value = False

        def bad_receipt(_messages):
            local.calls.append({**self.controls[0], "seconds": float("inf")})

        local.side_effect = bad_receipt
        model = CachedModel(local, path)
        with self.assertRaises(ValueError):
            model(masked_messages(self.cases[0], self.logs[0]))
        path.with_suffix.return_value.open.assert_not_called()
        self.assertFalse(model.calls)


class BoundaryBudgets(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = lines("boundary-cases.jsonl")
        cls.calls = verified_lines(RESULTS / "boundary-calls.jsonl", cls.cases)
        cls.scores = defaultdict(dict)
        with (RESULTS / "boundary.csv").open() as source:
            for row in csv.DictReader(source):
                cls.scores[row["day"], row["state"]][row["method"]] = {
                    k: float(v)
                    for k, v in row.items()
                    if k not in ("day", "state", "group", "pair", "method")
                }

    def test_saved_outcomes_subgroups_and_call_budgets(self):
        outcomes = {
            a.released.isoformat(): b.prior
            for a, b in pairwise(releases())
            if a.week + WEEK == b.week
        }
        report = json.loads((RESULTS / "boundary.json").read_text())
        self.assertEqual(self.scores.keys(), self.calls.keys())
        for (day, state), methods in self.scores.items():
            self.assertEqual(methods.keys(), report["overall"].keys())
            for score in methods.values():
                self.assertEqual(score["actual"], outcomes[day][STATES.index(state)])
        for label, n in (("sensitive", 23), ("stable", 23), ("2025", 26), ("2026", 20)):
            keys = [k for k, r in self.calls.items() if label in (r["group"], r["release"][:4])]
            self.assertEqual(len(keys), n)
            for method, summary in report["slices"][label].items():
                self.assertEqual(summary["n"], n)
                for field in ("absolute", "brier", "regret", "covered"):
                    expected = fmean(self.scores[k][method][field] for k in keys)
                    self.assertAlmostEqual(summary[field], expected)
        for arm in report["allocations"].values():
            for policy, plan in arm["policies"].items():
                self.assertEqual(plan["calls"], {"one": 46, "all": 92}.get(policy, 69))
                if policy not in ("one", "all", "random"):
                    selected = [self.calls[tuple(k)]["pair"] for k in plan["selected"]]
                    self.assertCountEqual(selected, range(1, 24))

    def test_exhaustive_random_schedules(self):
        # Five pairs include all three padded action changes and two pairs on one date.
        # Enumerate all 32 schedules directly, independently of fractional weights.
        cases = [x for x in self.cases if x["pair"] in (2, 11, 16, 17, 20)]
        pairs = list(zip(cases[::2], cases[1::2], strict=True))
        keys = [(x["release"], x["state"]) for x in cases]
        self.assertEqual(
            [k[1] for k in keys], ["VA", "AR", "UT", "CT", "DE", "AL", "MS", "AK", "ID", "GA"]
        )
        scores = {k: self.scores[k] for k in keys}
        calls = {k: self.calls[k] for k in keys}
        result = allocation(pairs, scores, calls)
        chosen = {
            "one": (),
            "all": tuple(range(10)),
            "sensitive": (0, 2, 4, 6, 8),
            "stable": (1, 3, 5, 7, 9),
            "fixed": (0, 3, 4, 7, 8),
            "margin": (1, 2, 4, 6, 8),
        }
        schedules = list(product((0, 1), (2, 3), (4, 5), (6, 7), (8, 9)))
        for arm in ("direct", "padded", "miro"):
            first = [calls[k]["miro" if arm == "miro" else "direct"][0] for k in keys]
            extra = [calls[k]["masked"] if arm == "padded" else calls[k][arm][1] for k in keys]
            policies = result[arm]["policies"]
            for policy, plan in policies.items():
                selections = schedules if policy == "random" else [chosen[policy]]
                totals = defaultdict(list)
                for slots in selections:
                    receipts = first + [extra[i] for i in slots]
                    totals["calls"].append(len(receipts))
                    for field in ("input_tokens", "decode_steps", "seconds"):
                        totals[field].append(sum(r[field] for r in receipts))
                    rows = [scores[k][arm if i in slots else "first"] for i, k in enumerate(keys)]
                    for field in ("regret", "brier", "absolute", "cost", "saving", "covered"):
                        totals[field].append(fmean(r[field] for r in rows))
                    totals["action_changes"].append(
                        sum(
                            r["reserve"] != scores[k]["first"]["reserve"]
                            for k, r in zip(keys, rows, strict=True)
                        )
                    )
                for field, values in totals.items():
                    with self.subTest(arm=arm, policy=policy, field=field):
                        self.assertAlmostEqual(plan[field], fmean(values))
                if policy in chosen:
                    self.assertCountEqual(plan["selected"], [keys[i] for i in chosen[policy]])
            for name, contrast in result[arm]["sensitive_minus"].items():
                self.assertAlmostEqual(
                    contrast["regret_difference"],
                    policies["sensitive"]["regret"] - policies[name]["regret"],
                )
                for day, value in contrast["drop_one"].items():
                    other = sum(v for d, v in contrast["day_totals"].items() if d != day)
                    self.assertAlmostEqual(value, other / sum(k[0] != day for k in keys))
