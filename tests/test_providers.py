import json
import subprocess
import sys
import unittest
from io import BytesIO, StringIO
from pathlib import Path
from unittest.mock import patch

from worldbranch import as_of, issue, switches
from worldbranch.market import example, validate
from worldbranch.mcp import call, serve
from worldbranch.providers import Budget, Ollama, Session, brief


def messages(calls, version="2025-06-18"):
    requests = [
        {
            "id": 0,
            "method": "initialize",
            "params": {
                "protocolVersion": version,
                "capabilities": {},
                "clientInfo": {"name": "check", "version": "1"},
            },
        },
        {"method": "notifications/initialized"},
        {"id": 1, "method": "tools/list"},
    ]
    for i, (name, args) in enumerate(calls, 2):
        requests.append(
            {"id": i, "method": "tools/call", "params": {"name": name, "arguments": args}}
        )
    return "".join(json.dumps({"jsonrpc": "2.0", **msg}) + "\n" for msg in requests).encode()


class TestTools(unittest.TestCase):
    def stdio(self, calls, version="2025-06-18"):
        entry = Path(__file__).resolve().parents[1] / "integrations/codex.py"
        process = subprocess.run(
            [sys.executable, "-B", str(entry)],
            cwd=entry.parent,
            input=messages(calls, version),
            capture_output=True,
            timeout=300,
            check=True,
        )
        self.assertEqual(process.stderr, b"")
        rows = [json.loads(s) for s in process.stdout.splitlines()]
        self.assertEqual([r["id"] for r in rows], list(range(2 + len(calls))))
        decoded = [r["result"] for r in rows]
        self.assertEqual(decoded[0]["protocolVersion"], version)
        for i, result in enumerate(decoded[2:], 1):
            self.assertEqual(result["_meta"]["worldbranch/callsRemaining"], 128 - i)
            if result["isError"] or version in ("2024-11-05", "2025-03-26"):
                self.assertNotIn("structuredContent", result)
            else:
                self.assertEqual(
                    json.loads(result["content"][0]["text"]), result["structuredContent"]
                )
        return decoded

    def test_stdio(self):
        args = {"state": "WA", "as_of": "2026-07-02"}
        f = issue(as_of(args["as_of"]), "WA")
        decoded = self.stdio(
            [
                ("wb_forecast", args),
                ("wb_compare", args),
                ("wb_score", dict(args, forecast_id=f.id)),
                ("wb_score", dict(args, forecast_id="wrong")),
                ("wb_bell", {"shots": 24}),
                ("wb_noise", {"joint": 0.1}),
            ]
        )
        tools = {t["name"]: t for t in decoded[1]["tools"]}
        self.assertEqual(
            set(tools),
            {
                "wb_forecast",
                "wb_compare",
                "wb_score",
                "wb_bell",
                "wb_noise",
                "wb_switches",
                "wb_stress",
                "wb_bands",
                "wb_market",
                "wb_measurement",
                "wb_council",
                "wb_spins",
                "wb_stockroom",
            },
        )
        for spec in tools.values():
            self.assertTrue(spec["annotations"]["readOnlyHint"])
            self.assertFalse(spec["annotations"]["openWorldHint"])
            self.assertFalse(spec["inputSchema"]["additionalProperties"])
        self.assertIs(tools["wb_switches"]["inputSchema"]["properties"]["reveal"]["default"], False)

        def value(n):
            return json.loads(decoded[n]["content"][0]["text"])

        self.assertEqual(value(2)["id"], f.id)
        self.assertNotIn("settlement", value(2))
        self.assertEqual(value(3)["comparison"]["alternative"], "acs15")
        self.assertEqual(value(4)["order"], ["issue", "score", "ingest"])
        self.assertTrue(decoded[5]["isError"])
        self.assertEqual(value(6)["recommended"], "correct")
        self.assertTrue(value(7)["reversal"])
        self.assertAlmostEqual(value(7)["switch"], 0.05)

    def test_discovered_market_is_editable_offline(self):
        _, listing = self.stdio([])
        tool = next(t for t in listing["tools"] if t["name"] == "wb_market")
        fields = tool["inputSchema"]["properties"]
        spec = fields["spec"]["examples"][0]
        self.assertEqual(fields["budget"]["maximum"], 8000)
        spec["evidence"] = "https://example.invalid/private"
        with (
            patch("socket.socket", side_effect=AssertionError("network")),
            patch("subprocess.Popen", side_effect=AssertionError("external process")),
            patch.object(Session, "request", side_effect=AssertionError("provider")),
        ):
            linked = call("wb_market", {"spec": spec, "budget": 6})
            self.assertEqual(linked["calls"], 6)
            self.assertNotIn(spec["evidence"], str(linked))
            self.assertEqual(linked["worlds"]["linked"]["buyer"]["gain"], -40)
            self.assertEqual(linked["worlds"]["alone"]["buyer"]["gain"], 80)
            spec["links"] = []
            isolated = call("wb_market", {"spec": spec, "budget": 4})
            self.assertFalse(isolated["reversal"])
            self.assertEqual(isolated["worlds"]["linked"], linked["worlds"]["alone"])
            self.assertNotEqual(isolated["checkpoint"], linked["checkpoint"])

    def test_stdio_reveal_is_explicit_and_per_call(self):
        args = {"comparator": "older", "state": "WA", "year": "2026"}
        _, _, hidden, bad, opened, again = self.stdio(
            [
                ("wb_switches", {**args, **extra})
                for extra in ({}, {"reveal": "false"}, {"reveal": True}, {"reveal": False})
            ],
            "2025-11-25",
        )
        self.assertTrue(bad["isError"])
        view = hidden["structuredContent"]
        self.assertEqual(view, again["structuredContent"])
        self.assertEqual((view["changes"], view["denominator"]), (1, 50))
        self.assertEqual(view["cases"][0]["day"], "2026-07-02")
        self.assertGreater(view["cases"][0]["gains"]["older"], 0)
        self.assertLess(view["cases"][0]["gains"]["network"], 0)
        for key in ("settled", "resolved", "outcome", "review", "5671", "2026-07-09"):
            self.assertNotIn(key, str(hidden))
            self.assertNotIn(key, str(bad))
        self.assertEqual(opened["structuredContent"]["cases"][0]["settled"]["actual"], 5671)
        self.assertEqual(opened["structuredContent"]["review"]["helped"], 1)

    def test_switch_pages_cover_the_same_decisions(self):
        original = switches()
        page = call("wb_switches", {})
        self.assertEqual(len(page["cases"]), 10)
        seen = []
        while True:
            self.assertEqual(page["offset"], len(seen))
            self.assertEqual(page["changes"], original["changes"])
            self.assertEqual(page["denominator"], original["denominator"])
            seen.extend((case["day"], case["state"]) for case in page["cases"])
            if page["next_offset"] is None:
                break
            self.assertEqual(page["next_offset"], len(seen))
            page = call("wb_switches", {"offset": page["next_offset"]})
        self.assertEqual(seen, [(case["day"], case["state"]) for case in original["cases"]])
        empty = call("wb_switches", {"state": "AK", "comparator": "older"})
        self.assertEqual(empty["cases"], [])
        self.assertIsNone(empty["next_offset"])

    def test_stockroom_valuation_and_path(self):
        requests = [
            ("wb_stockroom", {}),
            ("wb_stockroom", {"limit": 3, "delay_percent": 80, "day": 3}),
            ("wb_stockroom", {"day": 2}),
        ]
        left, right, invalid = self.stdio(requests)[2:]
        base, changed = left["structuredContent"], right["structuredContent"]
        self.assertEqual(base["checkpoint"], changed["checkpoint"])
        self.assertEqual(base["value"]["gain_cents"], 1200)
        self.assertEqual(changed["value"]["gain_cents"], -780)
        self.assertEqual(changed["events"]["reroute"]["moved"], 3)
        self.assertEqual(changed["events"]["late_keep"]["moved"], 0)
        self.assertTrue(invalid["isError"])

    def test_measurement_council_and_spins(self):
        calls = [
            (
                "wb_measurement",
                {"as_of": "2026-12-23", "state": "NH", "cost_cents": 25, "seen": 27},
            ),
            ("wb_council", {"price_cents": 775, "budget": 1664}),
            ("wb_council", {"price_cents": 775, "profile": "10000"}),
            ("wb_spins", {"sites": 3, "graph": "ring", "field": 2, "coupling": 2, "time": 5}),
            ("wb_spins", {"graph": "off"}),
        ]
        results = self.stdio(calls)[2:]
        for result in results:
            self.assertFalse(result["isError"], result)
            self.assertLess(len(result["content"][0]["text"]), 3500)
        plan, wait, reserve, ring, off = [r["structuredContent"] for r in results]
        self.assertEqual(plan["best"]["route"], ["VT", "NH"])
        self.assertEqual(plan["at_record"]["records"], 27)
        self.assertFalse(any(r["action"] == "sample" for r in plan["at_record"]["rule"]))
        self.assertEqual(wait["linked"]["price_ranges"]["both"], [796, 100000])
        self.assertEqual(wait["linked"]["next_profile"], "10000")
        self.assertEqual(reserve["linked"]["actors"], [])
        self.assertEqual(reserve["linked"]["excess_cents"], 57596)
        self.assertEqual(ring["convergence"]["gain_interval"], [-1, 1])
        self.assertAlmostEqual(off["gain"], 0)

    def test_unavailable_plans_and_wrong_profiles(self):
        for name, args in [
            ("wb_measurement", {"as_of": "2026-12-23", "state": "NH", "seen": 2, "records": 1}),
            ("wb_council", {"profile": "XX"}),
            ("wb_council", {"spec": None}),
            ("wb_council", {"budget": 1663}),
            ("wb_council", {"budget": 40961}),
            ("wb_council", {"price_cents": None}),
            ("wb_spins", {"sites": 9}),
            ("wb_spins", {"graph": "unknown"}),
        ]:
            with self.subTest(tool=name, args=args), self.assertRaises(ValueError):
                call(name, args)

    def test_stdio_conditional_tools(self):
        args = {"state": "ID", "as_of": "2026-07-02"}
        dated = {"state": "WA", "as_of": "2025-01-08T13:30:00Z"}
        results = self.stdio(
            [
                ("wb_stress", dict(args, ceiling=732)),
                ("wb_stress", args),
                ("wb_bands", dated),
                ("wb_market", {"budget": 312}),
                ("wb_market", {"spec": example(), "budget": 312}),
            ]
        )[2:]
        for result in results:
            self.assertFalse(result["isError"], result)
            self.assertNotIn("settlement", result["structuredContent"])
            self.assertLess(len(result["content"][0]["text"]), 3000)
        low, high, intervals, market, inline = [r["structuredContent"] for r in results]
        self.assertFalse(low["reversal"])
        self.assertEqual(low["certificate"]["level"], 732)
        self.assertEqual(high["level"], 733)
        self.assertGreater(high["original_gain"], 0)
        self.assertLess(high["gain_after"], 0)
        self.assertNotIn("changes", high["witness"])
        self.assertGreater(high["witness"]["changed_cells"], 0)
        self.assertNotIn("world", high)
        self.assertEqual(intervals["last_used"]["released_at"], dated["as_of"])
        self.assertEqual(intervals["models"]["network"]["history"]["status"]["count"], 9)
        self.assertEqual(market, inline)
        self.assertEqual(market["units"], "cents")
        self.assertEqual(market["worlds"]["linked"]["buyer"]["gain"], -15916)
        self.assertEqual(market["worlds"]["alone"]["buyer"]["gain"], 95438)
        self.assertEqual([c["seller"] for c in market["cuts"] if c["flips"]], ["NJ", "CT"])
        self.assertEqual(market["calls"], 312)
        self.assertEqual(market["checkpoint"], validate(example()).id)
        self.assertNotIn("trace", market)

    def test_invalid_arguments_and_market_budget(self):
        dated = {"as_of": "2026-07-02", "state": "WA"}
        bad = [
            ("wb_switches", {"reveal": 1}),
            ("wb_switches", {"reveal": None}),
            ("wb_switches", {"offset": -1}),
            ("wb_switches", {"limit": 21}),
            ("wb_switches", {"limit": True}),
            ("wb_switches", {"year": 2025}),
            ("wb_switches", {"state": None}),
            ("wb_switches", {"comparator": "unknown"}),
            ("wb_stress", dict(dated, scale="custom")),
            ("wb_stress", dict(dated, ceiling=True)),
            ("wb_stress", dict(dated, ceiling=10001)),
            ("wb_stress", dict(dated, world={"graph": "none"})),
            ("wb_bands", dict(dated, directory="/tmp")),
            ("wb_bands", dict(dated, as_of=None)),
            ("wb_bands", dict(dated, world={})),
            ("wb_market", {"spec": None}),
            ("wb_market", {"spec": "market.json"}),
            ("wb_market", {"spec": {"url": "https://example.invalid/"}}),
            ("wb_market", {"provider": "ollama"}),
            ("wb_market", {"file": "market.json"}),
            ("wb_market", {"budget": False}),
            ("wb_market", {"budget": 8001}),
            ("wb_market", {"spec": {**example(), "issued": "2025-02-06T13:29:59Z"}}),
            ("wb_forecast", dict(dated, world={"path": "/tmp"})),
        ]
        with patch("worldbranch.market.clear", side_effect=AssertionError("unexpected branch")):
            for name, args in bad:
                with self.subTest(name=name, keys=list(args)), self.assertRaises(ValueError):
                    call(name, args)
            with self.assertRaisesRegex(ValueError, "312 branch evaluations"):
                call("wb_market", {"budget": 311})

    def test_protocol_recovery_and_legacy_text(self):
        legacy = self.stdio([("wb_switches", {"limit": 1})], "2024-11-05")
        self.assertEqual(len(json.loads(legacy[2]["content"][0]["text"])["cases"]), 1)
        data = messages([("wb_switches", {"reveal": False})])
        duplicate = data.splitlines()[-1].replace(
            b'"reveal": false', b'"reveal":false,"reveal":true'
        )
        malformed = [
            duplicate,
            b'{"jsonrpc":"2.0","id":NaN,"method":"ping"}',
            b'{"jsonrpc":"2.0","id":"\\ud800","method":"ping"}',
            b'{"jsonrpc":"2.0","id":1,"method":"ping","params":{"x":1e999}}',
        ]
        out = StringIO()
        header, request, _ = data.rsplit(b"\n", 2)
        serve(BytesIO(b"\n".join([header, *malformed, request]) + b"\n"), out, 1)
        rows = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual([r["error"]["code"] for r in rows[2:-1]], [-32700] * 4)
        self.assertEqual(rows[-1]["result"]["_meta"]["worldbranch/callsRemaining"], 0)
        self.assertNotIn("settled", out.getvalue())

    def test_caps(self):
        out = StringIO()
        serve(
            BytesIO(
                b"bad\n"
                + b"x" * 38000
                + b"\n"
                + messages([("wb_bell", {"shots": 8000}), ("wb_bell", {})])
            ),
            out,
            1,
        )
        rows = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual(rows[0]["error"]["code"], -32700)
        self.assertEqual(rows[1]["error"]["code"], -32600)
        self.assertTrue(rows[-2]["result"]["isError"])
        self.assertIn("budget", rows[-1]["error"]["message"])

    def test_market_budget_is_separate_from_session_allowance(self):
        out = StringIO()
        data = messages(
            [
                ("wb_market", {"budget": 311}),
                ("wb_market", {"budget": 312}),
                ("wb_switches", {}),
            ]
        )
        serve(BytesIO(data), out, 2)
        refused, accepted, exhausted = [
            json.loads(line) for line in out.getvalue().splitlines()[2:]
        ]
        self.assertIn("312 branch evaluations", refused["result"]["content"][0]["text"])
        self.assertEqual(refused["result"]["_meta"]["worldbranch/callsRemaining"], 1)
        self.assertEqual(accepted["result"]["structuredContent"]["calls"], 312)
        self.assertEqual(accepted["result"]["_meta"]["worldbranch/callsRemaining"], 0)
        self.assertEqual(exhausted["error"]["code"], -32000)

    def test_misplaced_budget_never_runs_the_default_market(self):
        request = {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "wb_market", "budget": 1},
        }
        out = StringIO()
        with patch("worldbranch.mcp.simulate", side_effect=AssertionError("unexpected market")):
            serve(BytesIO(messages([]) + json.dumps(request).encode() + b"\n"), out, 1)
        result = json.loads(out.getvalue().splitlines()[-1])["result"]
        self.assertTrue(result["isError"])
        self.assertIn("params.arguments", result["content"][0]["text"])
        self.assertEqual(result["_meta"]["worldbranch/callsRemaining"], 0)

    def test_provider(self):
        forecast = issue(as_of("2026-07-02"), "WA")

        class Local:
            name = "deterministic"

            def estimate(self, prompt, budget):
                if "5671" in prompt or "2026-07-09" in prompt:
                    raise ValueError("future input")
                return 5600, {"output_tokens": 4}

        actor = Session(Local())
        self.assertNotIn("5671", brief(forecast))
        self.assertEqual(actor.request(forecast)["forecast"]["median"], 5600)
        with self.assertRaises(ValueError):
            actor.request(forecast)
        small = Session(Local(), Budget(prompt_bytes=4))
        with self.assertRaises(ValueError):
            small.request(forecast)
        self.assertEqual(small.used, 0)
        invalid = Session(Local(), Budget(output_tokens=2))
        with self.assertRaises(ValueError):
            invalid.request(forecast)
        self.assertEqual(invalid.used, 1)
        with self.assertRaises(ValueError):
            Ollama("remote:cloud")
