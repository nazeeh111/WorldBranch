"""No services. Check code paths that could silently spend extra calls or invent a vote."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from .audit import without_vote
from .feed import brief
from .protocol import MODEL, Budget, cases, classify, direct, encode, lines, request


class Protocol(unittest.TestCase):
    def test_case_caps(self):
        records = cases()
        self.assertEqual(len({c["id"] for c in records}), 24)
        for row in records:
            for i, count in enumerate((128, 128, 16)):
                call = direct(row["question"], i)
                self.assertEqual(call["messages"][1]["content"], row["question"])
                self.assertLess(len(encode(call)), 32768)
                self.assertEqual(call["max_tokens"], count)
                self.assertEqual(call["model"], MODEL)

    def test_abstain(self):
        def answer(s, reason):
            raw = encode(
                {
                    "object": "chat.completion",
                    "choices": [{"message": {"content": s}, "finish_reason": reason}],
                }
            )
            return classify(raw)[0]

        self.assertEqual(answer(" 1209 ", "stop"), 1209)
        for s in ("1209 filings", "-12", "1,209", "12.0", ""):
            self.assertIsNone(answer(s, "stop"))
        self.assertIsNone(answer("1209", "length"))

    def test_no_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            meter = Budget(Path(tmp), "case")
            with patch("research.native_runner.protocol.local", side_effect=OSError) as server:
                for i in range(3):
                    with self.assertRaises(ValueError):
                        meter.call("direct", direct("Question", i))
                with self.assertRaises(ValueError):
                    meter.call("direct", direct("Question", 0))
            self.assertEqual(server.call_count, 3)
            self.assertEqual(len(lines(meter.ledger)), 3)
            self.assertIsNone(meter.direct[0]["output_tokens"])
            self.assertEqual(meter.direct[0]["reason"], "transport_error")
            with self.assertRaises(FileExistsError):
                Budget(Path(tmp), "case")

    def test_score_edit(self):
        case = cases()[0]
        post = {"post_id": 1, "content": brief(case), "score": 0, "user_id": 1}
        reading = [dict(post, score=1)]
        trace = [
            (1, "create_post", post),
            (0, "refresh", {"posts": [post]}),
            (0, "like_post", {"post_id": 1}),
            (1, "refresh", {"posts": reading}),
        ]
        msg = [
            {"role": "user", "content": json.dumps(reading, indent=4)},
            {"role": "user", "content": case["question"]},
        ]
        raw = request({"model": MODEL, "messages": msg}, 16, True)
        edit = without_vote(trace, raw, brief(case))
        self.assertEqual(sum(x != y for x, y in zip(encode(raw), encode(edit), strict=True)), 1)
        self.assertEqual(json.loads(edit["messages"][0]["content"]), [post])
        self.assertIsNone(without_vote(trace, edit, brief(case)))
        self.assertIsNone(without_vote(trace[:2] + trace[3:], raw, brief(case)))
        self.assertIsNone(without_vote([*trace, trace[-1]], raw, brief(case)))
        self.assertEqual(raw["messages"][1], edit["messages"][1])

    def test_refusal_and_incomplete_metering(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fresh = Budget(root, "case")
            response = {
                "object": "chat.completion",
                "choices": [{"message": {"content": "42"}, "finish_reason": "stop"}],
            }
            with patch(
                "research.native_runner.protocol.local", return_value=(200, encode(response))
            ) as server:
                with self.assertRaises(ValueError):
                    fresh.call("direct", direct("x" * 32768, 0))
                server.assert_not_called()
                with self.assertRaisesRegex(ValueError, "generation cap"):
                    fresh.call("direct", direct("question", 0))
                self.assertEqual(server.call_count, 1)
                self.assertEqual(fresh.direct[0]["reason"], "usage_error")
                self.assertIsNone(fresh.direct[0]["answer"])
                self.assertIsNone(fresh.direct[0]["input_tokens"])
                self.assertEqual(len(lines(fresh.ledger)), 1)
                self.assertEqual(lines(fresh.path / "meter.jsonl"), fresh.direct)

    def test_lifetime_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            meter = Budget(Path(tmp), "case")
            meter.ledger.write_bytes(b"{}\n" * 168)
            with patch("research.native_runner.protocol.local") as server:
                with self.assertRaisesRegex(ValueError, "allowance"):
                    meter.call("direct", direct("question", 0))
                server.assert_not_called()
            self.assertEqual(len(lines(meter.ledger)), 168)
