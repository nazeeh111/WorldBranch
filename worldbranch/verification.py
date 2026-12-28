"""Recompute studio downloads with a bounded local engine and compare their contents.

Agreement checks arithmetic and the supplied assumptions. It cannot authenticate the
author of a file or prove when the evidence was acquired. Never load Python callbacks
from a saved run.
"""

from __future__ import annotations

import json
from pathlib import Path

from .archive import as_of
from .audit_design import design
from .council import SCHEMA as COUNCIL
from .council import council
from .decision import issue, replay
from .engine import canonical, digest
from .geo import DATA
from .market import example, validate
from .market import simulate as market
from .pool import simulate as pool
from .quantum import bell, paired_noise
from .spins import quench
from .stockroom import SCHEMA as STOCKROOM
from .stockroom import plan
from .world import Panel, World

LIMIT = 8 * 1024 * 1024


def _unique(items):
    d = dict(items)
    if len(d) != len(items):
        raise ValueError("ambiguous saved run with a repeated field")
    return d


def read_record(path):
    with Path(path).open("rb") as f:
        b = f.read(LIMIT + 1)
    if len(b) > LIMIT:
        raise ValueError("choose a saved JSON file up to 8 MiB")
    try:
        record = json.loads(b.decode("utf-8"), object_pairs_hook=_unique)
        canonical(record).encode("utf-8")  # reject non-finite values and unpaired surrogates
    except RecursionError as exc:
        raise ValueError("saved JSON is too deeply nested") from exc
    if not isinstance(record, dict):
        raise ValueError("expected a saved JSON object")
    return record


def _compare(actual, expected, path="run"):
    """JavaScript emits 1.0 as 1. Booleans are distinct from both."""
    if isinstance(expected, dict):
        if not isinstance(actual, dict) or actual.keys() != expected.keys():
            raise ValueError(f"saved fields differ at {path}")
        for k in expected:
            _compare(actual[k], expected[k], f"{path}.{k}")
        return
    if isinstance(expected, (tuple, list)):
        if not isinstance(actual, (list, tuple)) or len(expected) != len(actual):
            raise ValueError(f"saved length differs at {path}")
        for i, (a, b) in enumerate(zip(actual, expected)):
            _compare(a, b, f"{path}[{i}]")
        return
    if actual != expected or isinstance(actual, bool) != isinstance(expected, bool):
        raise ValueError(f"saved value differs at {path}")


def _market_result(calculation):
    return {
        **{k: v for k, v in calculation.items() if k not in ("trace", "label")},
        "branches": calculation["trace"]["branches"],
    }


def read_market(path, *, budget=8000):
    """Recompute a saved run once under the caller's allowance and keep its trace."""
    raw = read_record(path)
    if set(raw) == {"world", "result"}:
        run = market(raw["world"], budget=budget)
        _compare(raw["result"], _market_result(run))
        return raw["world"], run
    return validate(raw).thaw(), None


def load_market(path):
    """Accept a valid world or a matching World builder run."""
    return read_market(path)[0]


def _original(raw, directory):
    snapshot = raw["snapshot"]
    cp = issue(
        as_of(snapshot["origin"]["released_at"], directory=directory),
        snapshot["state"],
        World.read(snapshot["world"]),
    )
    _compare(raw, {"forecast_id": cp.id, "snapshot": cp.thaw()}, "original")
    return cp


def _recreate(record, original, directory):
    if original is not None:
        if set(record) != {"forecast_id", "gain", "gain_interval", "pairing", "trace"}:
            raise ValueError("only a paired claims replay takes a separate original")
        cp = _original(original, directory)
        return "claims branches", replay(cp, draws=record["trace"]["draws"])
    if "snapshot" in record:
        cp = _original(record, directory)
        return "claims forecast", {"forecast_id": cp.id, "snapshot": cp.thaw()}
    if "pairing" in record:
        raise ValueError("pass the corresponding forecast lock with --original")
    if set(record) == {"world", "result"} and isinstance(record["result"], dict):
        spec, result = record["world"], record["result"]
        if result.get("schema") == COUNCIL:
            run = council(
                spec, price_cents=result["price_cents"], block_ratio=result["block_ratio"]
            )
            del run["checkpoint"], run["caveats"]
            return "custom council", {"world": spec, "result": run}
        return "market", {"world": spec, "result": _market_result(market(spec))}
    if record.get("schema") == COUNCIL:
        return "example council", council(
            example(), price_cents=record["price_cents"], block_ratio=record["block_ratio"]
        )
    if record.get("schema") == STOCKROOM:
        return "stockroom", plan(**record["params"])
    if record.get("schema") == "worldbranch.audit/1":
        p = Panel(as_of(record["released_at"], directory=directory))
        return "measurement plan", design(
            p,
            record["state"],
            world=World.read(record["world"]),
            records=record["records"],
            cost_cents=record["cost_cents"],
            weight=record["prior_selected"],
        )
    if "workload_id" in record:
        p = Panel(as_of(record["released_at"], directory=directory))
        run = pool(
            p,
            record["state"],
            graph=record["graph"],
            price=record["price_cents"],
            seed=record["seed"],
        )
        return "service pool", {**run, "released_at": p.origin.current.source["released_at"]}
    if "parameters" in record and "convergence" in record:
        return "spin network", quench(**record["parameters"])
    if "program_id" in record:
        return "paired errors", paired_noise(**record["program"])
    if "original" in record and "trace" in record:
        params = dict(record["original"])
        del params["bell"]
        trace = record["trace"]
        return "Bell trials", bell(**params, seed=trace["seed"], shots=trace["draws"])
    raise ValueError("choose a full supported run or forecast lock, without summaries or edits")


def verify_run(record, *, original=None, directory=DATA):
    """Replay a saved studio result. Accept data only, with no imports from an input file."""
    if not isinstance(record, dict):
        raise ValueError("expected a saved run")
    try:
        kind, expected = _recreate(record, original, directory)
        _compare(record, expected)
    except (KeyError, IndexError, TypeError, OverflowError, RecursionError) as exc:
        raise ValueError("invalid saved run or unsupported settings") from exc
    return {
        "matches": True,
        "kind": kind,
        "recomputed_id": digest(expected),
        "scope": "Matches this SDK and the supplied inputs. Evidence provenance is separate.",
    }
