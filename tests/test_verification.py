"""Round trip complete studio results and reject partial or altered receipts."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from worldbranch import World, as_of, issue, market, quench, replay, stockroom_plan, verify_run
from worldbranch.council import council
from worldbranch.market import example
from worldbranch.mcp import MARKET_EXAMPLE
from worldbranch.quantum import bell, paired_noise
from worldbranch.verification import LIMIT, load_market, read_market, read_record


def portable(spec):
    result = market(spec)
    trace = result.pop("trace")
    result.pop("label")
    result["branches"] = trace["branches"]
    return json.loads(json.dumps({"world": spec, "result": result}))


class Verification(unittest.TestCase):
    def test_altered_inputs_and_calculation(self):
        record = portable(MARKET_EXAMPLE)
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp) / "market.json"
            p.write_text(json.dumps(record["world"]))
            self.assertEqual(load_market(p), MARKET_EXAMPLE)
            p.write_text(json.dumps(record))
            self.assertEqual(load_market(p), MARKET_EXAMPLE)
            self.assertEqual(verify_run(read_record(p))["kind"], "market")
            record["result"]["branches"]["linked_wait"][0]["accounts"][0] += 5
            p.write_text(json.dumps(record))
            with self.assertRaisesRegex(ValueError, r"linked_wait\[0\].accounts\[0\]"):
                load_market(p)
            with self.assertRaisesRegex(ValueError, "accounts"):
                verify_run(record)
        run = portable(example())
        run["world"]["slot_cents"] = 900
        with self.assertRaises(ValueError):
            verify_run(run)

    def test_replay_obeys_allowance(self):
        saved = portable(example())
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "saved.json"
            path.write_text(json.dumps(saved))
            with patch("worldbranch.market.clear") as clear:
                with self.assertRaisesRegex(ValueError, "312"):
                    read_market(path, budget=311)
                clear.assert_not_called()
            from worldbranch.market import clear as settle

            with patch("worldbranch.market.clear", wraps=settle) as clear:
                _, result = read_market(path, budget=312)
                self.assertEqual(result["calls"], 312)
                self.assertEqual(clear.call_count, 312)

    def test_shapes_and_types(self):
        r = portable(example())
        r["result"]["reversal"] = 1
        with self.assertRaisesRegex(ValueError, "reversal"):
            verify_run(r)
        r = portable(example())
        r["result"]["branches"]["alone_wait"].pop()
        with self.assertRaisesRegex(ValueError, "length"):
            verify_run(r)
        for x in [example(), {}, {"snapshot": []}, [], {"world": {}, "result": 0}]:
            with self.subTest(kind=type(x)), self.assertRaises(ValueError):
                verify_run(x)

    def test_malformed_records(self):
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp) / "saved.json"
            for text in [
                '{"x":1,"x":2}',
                '{"x":{"y":0,"y":1}}',
                '{"x": 1e999}',
                '{"x": NaN}',
                r'{"x":"\ud800"}',
                "[]",
                "{" * 4000,
                " " * (LIMIT + 1),
            ]:
                p.write_text(text)
                with self.assertRaises(ValueError):
                    read_record(p)

    def test_dated_forecast_and_pair(self):
        cp = issue(as_of("2026-07-02T12:30:00Z"), "WA", World(graph="acs15"))
        orig = {"forecast_id": cp.id, "snapshot": cp.thaw()}
        pair = replay(cp)
        self.assertTrue(verify_run(orig)["matches"])
        self.assertTrue(verify_run(pair, original=orig)["matches"])
        with self.assertRaisesRegex(ValueError, "original"):
            verify_run(pair)
        with self.assertRaises(ValueError):
            verify_run(bell(shots=4), original=orig)
        pair["trace"]["branches"]["reserve"][0]["idle"] += 1
        with self.assertRaisesRegex(ValueError, "idle"):
            verify_run(pair, original=orig)
        orig["snapshot"]["origin"]["released_at"] = "2026-07-02T12:29:59Z"
        with self.assertRaises(ValueError):
            verify_run(orig)

    def test_independent_labs(self):
        for result, key in [
            (quench(sites=3, noise=0.25, steps=6), "gain"),
            (bell(phase=1, shots=9), "paired_se"),
            (paired_noise(draws=8), "slope"),
            (stockroom_plan(delay_percent=68), "calls"),
            (council(price_cents=753), "weight"),
        ]:
            with self.subTest(key=key):
                data = json.loads(json.dumps(result))
                self.assertTrue(verify_run(data)["matches"])
                data[key] += 1
                with self.assertRaisesRegex(ValueError, key):
                    verify_run(data)


if __name__ == "__main__":
    unittest.main()
