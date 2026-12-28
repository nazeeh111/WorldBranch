"""Read-only Model Context Protocol tools. Standard input and output, one JSON object a line."""

from __future__ import annotations

import json
import sys

from . import __version__
from .archive import as_of
from .audit_design import design
from .bands import bands
from .council import council
from .decision import challenge, issue, replay
from .engine import canonical, integer
from .geo import STATES
from .ledger import cycle
from .market import SCHEMA, example, simulate
from .quantum import bell, paired_noise
from .spins import quench
from .stockroom import DEFAULTS, plan
from .switches import switches
from .transport import SCALE, stress
from .world import Panel, World

VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
LIMIT = 32768
MARKET_BUDGET = 8000
DATED = {
    "as_of": {"type": "string", "description": "ISO Eastern date, or timestamp with offset"},
    "state": {"type": "string", "enum": list(STATES)},
}
REQUEST = {
    **DATED,
    "world": {
        "type": "object",
        "description": "Graph (acs20, acs15, none or shuffle), strength, seed, edges and contract edits",
    },
}
CIRCUIT = {
    "seed": {"type": "integer", "minimum": 0, "maximum": 2**32 - 1},
    "shots": {"type": "integer", "minimum": 2, "maximum": 1024},
    "dephase": {"type": "number", "minimum": 0, "maximum": 0.5},
    "fee": {"type": "number", "minimum": 0, "maximum": 1},
}
# A complete inline input that an agent can adapt directly from tools/list.
MARKET_EXAMPLE = {
    "schema": SCHEMA,
    "title": "Two desks",
    "evidence": "Hypothetical loads",
    "issued": "2026-07-02T12:30:00Z",
    "buyer": "A",
    "agents": [
        {"name": "A", "capacity": 2, "rush_cents": 100},
        {"name": "B", "capacity": 3, "rush_cents": 100},
    ],
    "links": [{"seller": "B", "customer": "A", "units": 2, "price_cents": 40, "cost_cents": 25}],
    "scenarios": [
        {
            "id": "busy",
            "observed": "2026-06-25T12:30:00Z",
            "released": "2026-07-02T12:30:00Z",
            "weight": 1,
            "load": [4, 1],
        }
    ],
    "block": 2,
    "slot_cents": 60,
    "seed": 1701,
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
    tool(
        "wb_switches",
        "Find historical disagreements at published terms. Outcomes stay hidden unless reveal "
        "is true. Positive dollar gains favor reserve. Pass next_offset as offset to continue.",
        {
            "comparator": {
                "type": "string",
                "enum": ["local", "older", "half", "shuffle"],
                "default": "local",
                "description": "State-only, older flows, half strength or shuffled routes.",
            },
            "state": DATED["state"],
            "year": {"type": "string", "enum": ["2025", "2026"]},
            "reveal": {"type": "boolean", "default": False},
            "offset": {"type": "integer", "minimum": 0, "default": 0},
            "limit": {"type": "integer", "minimum": 1, "maximum": 20, "default": 10},
        },
        (),
    ),
    tool(
        "wb_stress",
        "Find the first feasible routing change reversing the order with geographic totals "
        "fixed. Start from full unedited acs20 flows. Gains are in dollars.",
        {
            **DATED,
            "world": {
                "type": "object",
                "description": "Optional contract edits, e.g. price_cents and rush_cents.",
            },
            "scale": {"type": "string", "enum": ["relative", "survey"], "default": "relative"},
            "ceiling": {
                "type": "integer",
                "minimum": 0,
                "maximum": SCALE,
                "description": "Ten-thousandths of flow (default 1000) or survey scale (default 10000).",
            },
        },
    ),
    tool(
        "wb_bands",
        "Compare raw and past-error count intervals for the full network and local model. "
        "Uses only reports released by as_of. Leaves the original decision unchanged.",
        DATED,
    ),
    tool(
        "wb_measurement",
        "Price a hypothetical audit before choosing an action. Dollars of expected value "
        "after observation costs. See the stopping rule at the chosen number of records.",
        {
            **REQUEST,
            "cost_cents": {"type": "integer", "minimum": 0, "maximum": 10**6, "default": 5},
            "records": {"type": "integer", "minimum": 0, "maximum": 100, "default": 100},
            "weight": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.5},
            "seen": {"type": "integer", "minimum": 0, "maximum": 100, "default": 0},
        },
    ),
    tool(
        "wb_council",
        "Compare all joint orders in a market of 2–8 offices. Examine one profile in both "
        "networks. A 1 in the profile buys that office's block, in input order. Costs in cents.",
        {
            "spec": {"type": "object", "description": "Same inline market as wb_market."},
            "price_cents": {"type": "integer", "minimum": 1, "maximum": 100000},
            "block_ratio": {"type": "number", "minimum": 0.01, "maximum": 1, "default": 0.15},
            "profile": {"type": "string", "pattern": "^[01]{2,8}$"},
            "budget": {
                "type": "integer",
                "minimum": 1,
                "maximum": 40960,
                "default": 40960,
                "description": "Two networks × 2 to the number of offices × scenario count.",
            },
        },
        (),
    ),
    tool(
        "wb_stockroom",
        "Compare keeping or sending inventory after day two. Expected values use all "
        "192 future order sequences. The displayed event is one hypothetical path.",
        {
            **{
                k: {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": {
                        "limit": 6,
                        "delay_percent": 100,
                        "trial": 2**32 - 1,
                        "seed": 2**32 - 1,
                    }.get(k, 10**6),
                    "default": v,
                }
                for k, v in DEFAULTS.items()
            },
            "day": {"type": "integer", "minimum": 3, "maximum": 5, "default": 4},
        },
        (),
    ),
    tool(
        "wb_spins",
        "Simulate an Ising network on a classical CPU with a local pulse and without. "
        "Read the final gain and splitting interval. A range spanning zero admits either action.",
        {
            "sites": {"type": "integer", "minimum": 2, "maximum": 8},
            "graph": {"type": "string", "enum": ["chain", "ring", "off"]},
            "steps": {"type": "integer", "minimum": 4, "maximum": 96},
            "time": {"type": "number", "minimum": 0, "maximum": 5},
            "coupling": {"type": "number", "minimum": -2, "maximum": 2},
            "field": {"type": "number", "minimum": 0, "maximum": 2},
            "noise": {"type": "number", "minimum": 0, "maximum": 0.5},
            "seed": {"type": "integer", "minimum": 0, "maximum": 2**31 - 1},
        },
        (),
    ),
    tool(
        "wb_market",
        "Compare reserve and wait in a conditional capacity market, linked and isolated. "
        "Test every single-link cut. Costs and gains are in cents. Omit spec for New York.",
        {
            "spec": {
                "type": "object",
                "description": f"Inline {SCHEMA}. Each observed scenario must be released by "
                "issue time. Order load counts like agents. Evidence is plain text.",
                "examples": [MARKET_EXAMPLE],
            },
            "budget": {
                "type": "integer",
                "minimum": 1,
                "maximum": MARKET_BUDGET,
                "default": MARKET_BUDGET,
                "description": "(4 + 2 × links) × scenarios evaluations. New York needs 312.",
            },
        },
        (),
    ),
]


def _switches(args):
    reveal = args.get("reveal", False)
    if type(reveal) is not bool:
        raise ValueError("reveal must be a boolean")
    start = integer(args.get("offset", 0), "offset")
    stop = start + integer(args.get("limit", 10), "limit", 1, 20)
    comparator = args.get("comparator", "local")
    result = switches(comparator, state=args.get("state"), year=args.get("year"), reveal=reveal)
    # Keep the outcome boundary explicit even when the historical index gains new columns.
    fields = ["day", "state", "advance", "threshold", "origin"]
    if reveal:
        fields.extend(["settled", "resolved", "outcome"])
    page = []
    for case in result["cases"][start:stop]:
        row = {key: case[key] for key in fields}
        row["gains"] = {key: case["gains"][key] for key in ("network", comparator)}
        page.append(row)
    result.update(cases=page, offset=start, next_offset=stop if stop < result["changes"] else None)
    return result


def _stress(panel, state, world, args):
    scale = args.get("scale", "relative")
    ceiling = args.get("ceiling", 1000 if scale == "relative" else SCALE)
    result = stress(panel, state, world, scale=scale, ceiling=ceiling)
    result["origin"] = panel.origin.current.source
    result.pop("world", None)
    for key in ("previous", "witness", "certificate"):
        item = result.get(key)
        if item and "changes" in item:
            item["changed_cells"] = len(item.pop("changes"))
    return result


def _market(args):
    budget = integer(args.get("budget", MARKET_BUDGET), "budget", 1, MARKET_BUDGET)
    spec = args["spec"] if "spec" in args else example()
    result = simulate(spec, budget=budget)
    trace = result.pop("trace")
    result.update(
        trace_id=trace["id"],
        checkpoint=trace["checkpoint"],
        buyer=spec["buyer"],
        agents=[agent["name"] for agent in spec["agents"]],
        units="cents",
    )
    for cut in result["cuts"]:
        route = spec["links"][cut["link"]]
        cut.update(seller=route["seller"], customer=route["customer"])
    return result


def _council(args):
    spec = args.get("spec", example())
    if not isinstance(spec, dict):
        raise ValueError("expected an inline market")
    budget = integer(args.get("budget", 40960), "budget", 1, 40960)
    if "price_cents" in args:
        integer(args["price_cents"], "price_cents", 1, 100000)
    result = council(
        spec,
        price_cents=args.get("price_cents"),
        block_ratio=args.get("block_ratio", 0.15),
        budget=budget,
    )
    key = args.get("profile", result["linked"]["baseline"])
    if len(key) != len(result["offices"]) or set(key) - set("01"):
        raise ValueError("one bit per office in input order")
    for name in ("linked", "disconnected"):
        arm = result[name]
        # A compact comparison of the same orders in the two networks.
        row = arm["profiles"][int(key, 2)]
        result[name] = {
            "profile": key,
            "reserve": row["reserve"],
            "expected_cents": row["cost_cents"],
            "excess_cents": row["loss_cents"],
            "next_profile": row["next_key"],
            "actors": row["actors"],
            "price_ranges": row["price_ranges"],
            "stable_count": len(arm["nash"]),
            "first_stable": next(iter(arm["nash"]), None),
            "first_cheapest": arm["cheapest"][0],
            "private_switch_cents": [a["gain_cents"] for a in row["offices"]],
            "other_switch_cents": [a["externality_cents"] for a in row["offices"]],
        }
    result.pop("routes")
    result.pop("caveats")
    result["label"] = (
        "Conditional trades. Positive switch amounts are savings, in office order. "
        "Price ranges include ties and both endpoints. Null means no eligible price."
    )
    return result


def call(name, args):
    spec = next((t["inputSchema"] for t in TOOLS if t["name"] == name), None)
    if not spec:
        raise ValueError("unknown tool. Use tools/list to see supported operations")
    if not isinstance(args, dict) or not args.keys() <= spec["properties"].keys():
        raise ValueError(f"{name} accepts only these arguments: " + ", ".join(spec["properties"]))
    for key in spec["required"]:
        if key not in args:
            raise ValueError(f"{name} requires {key}")
    for key, value in args.items():
        field = spec["properties"][key]
        if field["type"] == "string" and (not isinstance(value, str) or not value.strip()):
            raise ValueError(f"{key} must be a nonempty string")
        if "enum" in field and value not in field["enum"]:
            raise ValueError(f"choose {key} from " + ", ".join(field["enum"]))
    if name == "wb_switches":
        return _switches(args)
    if name == "wb_market":
        return _market(args)
    if name == "wb_council":
        return _council(args)
    if name == "wb_stockroom":
        day = integer(args.get("day", 4), "day", 3, 5)
        r = plan(**{k: v for k, v in args.items() if k != "day"})
        return {
            "id": r["id"],
            "label": "Hypothetical meal kits. Costs and savings in cents.",
            "checkpoint": r["checkpoint"]["id"],
            "params": r["params"],
            "calls": r["calls"],
            "saved_calls": r["saved_calls"],
            "value": r["value"],
            "illustrative_day": day,
            "events": {
                name: branch["events"][day - 3]["observation"]
                for name, branch in r["branches"].items()
            },
        }
    if name == "wb_spins":
        out = quench(**args)
        out["branches"] = {
            k: {"loss": branch["loss"], "coarse_loss": branch["coarse_loss"]}
            for k, branch in out["branches"].items()
        }
        return out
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
    state = args["state"]
    when = args["as_of"]
    if name == "wb_bands":
        return bands(when, state)
    world = World.read(args.get("world", {}))
    panel = Panel(as_of(when))
    if name == "wb_measurement":
        seen = integer(args.get("seen", 0), "seen", 0, 100)
        out = design(
            panel,
            state,
            world=world,
            cost_cents=args.get("cost_cents", 5),
            records=args.get("records", 100),
            weight=args.get("weight", 0.5),
        )
        out["route_count"] = len(out.pop("routes"))
        policy = out.pop("policy")
        if seen and seen >= len(policy):
            raise ValueError("the chosen observation count exceeds this plan")
        out["at_record"] = policy[seen] if policy else None
        return out
    if name == "wb_stress":
        return _stress(panel, state, world, args)
    snapshot = issue(panel, state, world)
    if name == "wb_score":
        if snapshot.id != args["forecast_id"]:
            raise ValueError("this evidence and world do not reproduce that original")
        receipt = cycle(when, state, world)
        return {k: receipt[k] for k in ("forecast_id", "status", "order", "settlement", "mode")}
    d = snapshot.thaw()
    core = {
        "id": snapshot.id,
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
        run = replay(snapshot)
        core.update(
            comparison=challenge(panel, state, world),
            paired_shock_digest=run["pairing"],
            paired_saving_interval=run["gain_interval"],
            calls=run["trace"]["calls"],
        )
    return core


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate JSON key")
    return obj


def serve(source=None, sink=None, limit=128):
    source = sys.stdin.buffer if source is None else source
    sink = sys.stdout if sink is None else sink
    integer(limit, "calls", 1, 100000)
    state = "start"
    structured = False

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
            # Reject ambiguous flags (especially reveal), non-finite numbers and lone surrogates.
            msg = json.loads(line.decode("utf-8"), object_pairs_hook=_unique)
            canonical(msg).encode("utf-8")
        except (ValueError, RecursionError):
            reply(None, err=(-32700, "Parse error"))
            continue
        if (
            not isinstance(msg, dict)
            or msg.get("jsonrpc") != "2.0"
            or not isinstance(msg.get("method"), str)
            or "error" in msg
            or "result" in msg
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
        if state == "ready" and method == "tools/call":
            if limit <= 0:
                reply(i, err=(-32000, "Call budget exhausted"))
                continue
            limit -= 1
        params = msg.get("params", {})
        if not isinstance(params, dict):
            reply(i, err=(-32602, "Expected parameters object"))
        elif method == "ping":
            reply(i, {})
        elif method == "initialize" and state == "start":
            requested = params.get("protocolVersion")
            version = requested if requested in VERSIONS else VERSIONS[0]
            structured = version in ("2025-11-25", "2025-06-18")
            reply(
                i,
                {
                    "protocolVersion": version,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "worldbranch", "version": __version__},
                    "instructions": (
                        f"Read-only local data. {limit} tool attempts, {LIMIT} bytes per request. "
                        "Only wb_score and wb_switches with reveal=true disclose later outcomes."
                    ),
                },
            )
            state = "initializing"
        elif state != "ready":
            reply(i, err=(-32002, "Initialize the session first"))
        elif method == "tools/list":
            reply(i, {"tools": TOOLS})
        elif method == "tools/call":
            try:
                # A misplaced budget or spec must never trigger the default market.
                if params.keys() - {"name", "arguments", "_meta"}:
                    raise ValueError("Place tool inputs under params.arguments")
                if not isinstance(params.get("_meta", {}), dict):
                    raise TypeError("params._meta must be an object")
                value = call(params.get("name"), params.get("arguments", {}))
                answer = {"content": [{"type": "text", "text": canonical(value)}], "isError": False}
                if structured:
                    answer["structuredContent"] = value
            except (ValueError, KeyError, TypeError, ArithmeticError, RecursionError) as e:
                answer = {"content": [{"type": "text", "text": str(e)[:256]}], "isError": True}
            answer["_meta"] = {"worldbranch/callsRemaining": limit}
            reply(i, answer)
        else:
            reply(i, err=(-32601, "Method not found"))


if __name__ == "__main__":
    serve()
