"""Read-only Model Context Protocol tools. Standard input and output, one JSON object a line."""

from __future__ import annotations

import json
import sys

from . import __version__
from .archive import as_of
from .decision import analyze
from .engine import canonical, integer
from .geo import STATES
from .ledger import cycle
from .quantum import bell, paired_noise
from .world import World

VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
LIMIT = 32768
REQUEST = {
    "as_of": {"type": "string", "description": "ISO Eastern date, or timestamp with offset"},
    "state": {"type": "string", "enum": list(STATES)},
    "world": {
        "type": "object",
        "description": "Optional graph, strength, seed, edges and contract edits",
    },
}
CIRCUIT = {
    "seed": {"type": "integer", "minimum": 0, "maximum": 2**32 - 1},
    "shots": {"type": "integer", "minimum": 2, "maximum": 1024},
    "dephase": {"type": "number", "minimum": 0, "maximum": 0.5},
    "fee": {"type": "number", "minimum": 0, "maximum": 1},
}


def tool(name, desc, args=REQUEST, required=("as_of", "state")):
    return {
        "name": name,
        "description": desc,
        "inputSchema": {
            "type": "object",
            "properties": args,
            "required": list(required),
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False},
    }


TOOLS = [
    tool("wb_forecast", "Rebuild and freeze a residence forecast. No future outcomes."),
    tool(
        "wb_compare",
        "Replay matched conditional branches and find the assumption that reverses the action.",
    ),
    tool(
        "wb_score",
        "Explicitly reveal a later report and score a named original. Missing outcomes stay open.",
        {**REQUEST, "forecast_id": {"type": "string", "pattern": "^[a-f0-9]{64}$"}},
        ("as_of", "state", "forecast_id"),
    ),
    tool(
        "wb_noise",
        "Compare independence with correlated phase flips on a Bell pair. Conditional CPU simulation.",
        {
            key: {"type": "number", "minimum": 0, "maximum": 1}
            for key in ("first", "second", "joint", "fee")
        },
        (),
    ),
    tool(
        "wb_bell",
        "Simulate two phase-correction choices on a classical CPU with matched shocks.",
        CIRCUIT,
        (),
    ),
]


def call(name, args):
    spec = next((t["inputSchema"] for t in TOOLS if t["name"] == name), None)
    if (
        not spec
        or not isinstance(args, dict)
        or not set(spec["required"]) <= args.keys() <= spec["properties"].keys()
    ):
        raise ValueError("unknown tool or invalid arguments")
    if name == "wb_noise":
        out = paired_noise(**args)
        out["trace_id"] = out.pop("trace")["id"]
        return out
    if name == "wb_bell":
        integer(args.get("shots", 256), "shots", 2, 1024)
        integer(args.get("seed", 1701), "seed", 0, 2**32 - 1)
        result = bell(**args)
        result["trace_id"] = result.pop("trace")["id"]
        return result
    world = World.read(args.get("world", {}))
    state = args["state"]
    when = args["as_of"]
    if not isinstance(when, str):
        raise ValueError("use an ISO date")
    result = analyze(as_of(when), state, world)
    d = result["checkpoint"]
    if name == "wb_score":
        if result["id"] != args["forecast_id"]:
            raise ValueError("this evidence and world do not reproduce that original")
        receipt = cycle(when, state, world)
        return {k: receipt[k] for k in ("forecast_id", "status", "order", "settlement", "mode")}
    core = {
        "id": result["id"],
        "state": state,
        "origin": d["origin"],
        "advance": d["advance"],
        "estimate_marker": d["estimate_marker"],
        "fallback": d["zero_fallback"],
        "forecast": d["forecast"],
        "terms": d["terms"],
        "references": d["references"],
        "cutoff": d["cutoff"],
        "label": "Conditional costs. No identified intervention effect.",
    }
    if name == "wb_compare":
        run = result["branches"]
        core.update(
            comparison=result["challenge"],
            paired_shock_digest=run["pairing"],
            paired_saving_interval=run["gain_interval"],
            calls=run["trace"]["calls"],
        )
    return core


def serve(source=None, sink=None, limit=128):
    source = sys.stdin.buffer if source is None else source
    sink = sys.stdout if sink is None else sink
    integer(limit, "calls", 1, 100000)
    state = "start"

    def reply(i, result=None, err=None):
        out = {"jsonrpc": "2.0", "id": i}
        if err:
            out["error"] = {"code": err[0], "message": err[1]}
        else:
            out["result"] = result
        sink.write(canonical(out) + "\n")
        sink.flush()

    while line := source.readline(LIMIT + 1):
        if len(line) > LIMIT:
            while line and not line.endswith(b"\n"):
                line = source.readline(LIMIT + 1)
            reply(None, err=(-32600, "Request too large"))
            continue
        try:
            msg = json.loads(line)
        except (ValueError, RecursionError):
            reply(None, err=(-32700, "Parse error"))
            continue
        if (
            not isinstance(msg, dict)
            or msg.get("jsonrpc") != "2.0"
            or not isinstance(msg.get("method"), str)
        ):
            reply(None, err=(-32600, "Invalid request"))
            continue
        method = msg["method"]
        if "id" not in msg:
            if method == "notifications/initialized" and state == "initializing":
                state = "ready"
            continue
        i = msg["id"]
        if type(i) not in (str, int):
            reply(None, err=(-32600, "Invalid request id"))
            continue
        params = msg.get("params", {})
        if not isinstance(params, dict):
            reply(i, err=(-32602, "Expected parameters object"))
        elif method == "ping":
            reply(i, {})
        elif method == "initialize" and state == "start":
            requested = params.get("protocolVersion")
            reply(
                i,
                {
                    "protocolVersion": requested if requested in VERSIONS else VERSIONS[0],
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "worldbranch", "version": __version__},
                },
            )
            state = "initializing"
        elif state != "ready":
            reply(i, err=(-32002, "Initialize the session first"))
        elif method == "tools/list":
            reply(i, {"tools": TOOLS})
        elif method == "tools/call":
            if limit <= 0:
                reply(i, err=(-32000, "Call budget exhausted"))
                continue
            limit -= 1
            try:
                value = call(params["name"], params.get("arguments", {}))
                reply(
                    i, {"content": [{"type": "text", "text": canonical(value)}], "isError": False}
                )
            except (ValueError, KeyError, TypeError, ArithmeticError, RecursionError) as e:
                reply(i, {"content": [{"type": "text", "text": str(e)[:256]}], "isError": True})
        else:
            reply(i, err=(-32601, "Method not found"))


if __name__ == "__main__":
    serve()
