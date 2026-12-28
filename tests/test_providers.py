import json
import subprocess
import sys
import unittest
from io import BytesIO, StringIO
from pathlib import Path

from worldbranch import as_of, issue
from worldbranch.mcp import serve
from worldbranch.providers import Budget, Ollama, Session, brief


def messages(calls):
    requests = [
        {
            "id": 0,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-06-18",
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
    def test_stdio(self):
        args = {"state": "WA", "as_of": "2026-07-02"}
        f = issue(as_of(args["as_of"]), "WA")
        data = messages(
            [
                ("wb_forecast", args),
                ("wb_compare", args),
                ("wb_score", dict(args, forecast_id=f.id)),
                ("wb_score", dict(args, forecast_id="wrong")),
                ("wb_bell", {"shots": 24}),
                ("wb_noise", {"joint": 0.1}),
            ]
        )
        entry = Path(__file__).resolve().parents[1] / "integrations/codex.py"
        rows = subprocess.run(
            [sys.executable, str(entry)],
            cwd=entry.parent,
            input=data,
            capture_output=True,
            timeout=300,
            check=True,
        ).stdout.splitlines()
        decoded = [json.loads(s)["result"] for s in rows]
        self.assertEqual(decoded[0]["protocolVersion"], "2025-06-18")
        self.assertEqual(len(decoded[1]["tools"]), 5)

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
