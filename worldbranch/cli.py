"""WorldBranch command line. All commands except an explicitly selected provider run offline."""

import argparse
import json
import sqlite3
from pathlib import Path

from .archive import as_of, releases
from .decision import analyze, issue, replay
from .engine import Checkpoint, canonical
from .geo import DATA
from .ledger import Ledger, cycle
from .receipts import inspect_open, publish
from .report import report
from .verification import load_market, read_market
from .world import World


def main(argv=None):
    ap = argparse.ArgumentParser(prog="worldbranch", description=__doc__)
    commands = ap.add_subparsers(dest="command", required=True)

    def command(name, help):
        p = commands.add_parser(name, help=help)
        p.add_argument("-o", "--out", type=Path, help="new file, otherwise standard output")
        p.add_argument("--data", type=Path, default=DATA)
        return p

    for name, help in [
        ("issue", "freeze one original"),
        ("replay", "run both actions on the same shocks"),
        ("cycle", "score, then ingest the next release"),
        ("report", "export a Markdown report"),
        ("analyze", "full sensitivity report as JSON"),
    ]:
        p = command(name, help)
        p.add_argument("date", help="Eastern date or offset-aware issue time")
        p.add_argument("state", help="two-letter code")
        p.add_argument("--world", type=Path, help="JSON world override")
        if name in ("report", "cycle"):
            p.add_argument("--through", help="latest publication allowed for scoring")
        if name == "report":
            p.add_argument("--reveal", action="store_true", help="include historical outcome")
        if name == "cycle":
            p.add_argument("--db", default=":memory:")
        if name == "replay":
            p.add_argument("--budget", type=int, default=4096)
            p.add_argument("--draws", type=int)
    p = command("frozen", "replay an exported issue file")
    p.add_argument("file", type=Path)
    p = command("publish", "write a prospective cohort locally")
    p.add_argument("date")
    p.add_argument("file", type=Path)
    p.add_argument("--db", required=True)
    p = command("resolve", "rebuild prospective locks, then score only published outcomes")
    p.add_argument("file", type=Path)
    p.add_argument("--through")
    p = command("advance", "score a locked issue or cohort, then publish the next prefix")
    p.add_argument("original", type=Path)
    p.add_argument("report", help="eight-digit archived document or new DOL .txt/.pdf path")
    p.add_argument("destination", type=Path)
    p = command("verify", "recompute a full studio download and check every field")
    p.add_argument("file", type=Path)
    p.add_argument("--original", type=Path, help="matching issue file for a paired claims replay")
    p = command("audit", "verify the local event journal")
    p.add_argument("file", type=Path)
    p = commands.add_parser("export", help="write a portable, offline HTML casebook")
    p.add_argument("--data", type=Path, default=DATA)
    p.add_argument("file", type=Path)
    p.add_argument("--case", nargs=2, action="append", metavar=("DATE", "STATE"))
    p.add_argument(
        "--market", type=Path, help="open the offline casebook on an applied market JSON"
    )
    p = command("stockroom", "fork a five-day inventory plan from the second evening")
    for key, value in dict(
        seed=17,
        trial=0,
        limit=6,
        delay_percent=50,
        bay_rush_cents=1000,
        hill_rush_cents=1200,
        dispatch_cents=600,
        per_kit_cents=100,
        transfer_cents=300,
    ).items():
        p.add_argument("--" + key.replace("_", "-"), type=int, default=value)
    p.add_argument("--summary", action="store_true")
    p = command("council", "enumerate all office orders and best responses")
    p.add_argument("file", nargs="?", type=Path)
    p.add_argument("--price", type=int, help="reservation price in cents")
    p.add_argument("--ratio", type=float, default=0.15)
    p.add_argument("--budget", type=int, default=40960, help="maximum council clearings")
    p.add_argument("--summary", action="store_true")
    p = command("briefing", "ask a simulated participant about recorded trades")
    p.add_argument("file", nargs="?", type=Path)
    p.add_argument("--agent")
    p.add_argument("--question", choices=["act", "pay", "failure", "test"], default="act")
    p = command("spins", "evolve an Ising network with and without a pulse")
    p.add_argument("--graph", choices=["chain", "ring", "off"], default="chain")
    for key, value in dict(
        sites=5, steps=32, coupling=1.0, field=0.85, time=2.0, noise=0.0, seed=1701
    ).items():
        p.add_argument("--" + key, type=type(value), default=value)
    p.add_argument("--summary", action="store_true")
    p = command("measurement", "compare stopping early, fixed audit and no sample")
    p.add_argument("date")
    p.add_argument("state")
    p.add_argument("--records", type=int, default=100)
    p.add_argument("--cost-cents", type=int, default=5)
    p.add_argument("--weight", type=float, default=0.5)
    p.add_argument("--summary", action="store_true")
    p = command("market", "evaluate a custom capacity network locally")
    p.add_argument("file", nargs="?", type=Path, help="market JSON or omit for a public example")
    p.add_argument("--template", action="store_true", help="write the editable world only")
    p.add_argument("--budget", type=int, default=8000)
    p.add_argument("--summary", action="store_true", help="omit branch logs")
    p = command("depend", "test the complete range of joint rates for two binary events")
    p.add_argument("file", type=Path, help="risk-table JSON")
    p.add_argument("--summary", action="store_true", help="omit individual trials")
    p = command("noise", "test two correlated Pauli errors on an editable circuit")
    p.add_argument("file", nargs="?", type=Path, help="circuit JSON or omit for a Bell pair")
    p.add_argument("--summary", action="store_true", help="omit individual trials")
    p = command("bell", "branch a noisy Bell circuit")
    p.add_argument("--dephase", type=float, default=0.08)
    p.add_argument("--shots", type=int, default=256)
    p.add_argument("--seed", type=int, default=1701)
    p = command("advise", "ask one explicitly selected local model for an alternative")
    p.add_argument("date")
    p.add_argument("state")
    p.add_argument("--provider", choices=["ollama", "llama"], required=True)
    p.add_argument("--model", required=True, help="local Ollama name or local GGUF path")
    p.add_argument("--binary", type=Path, help="trusted llama.cpp CLI path")
    p.add_argument("--timeout", type=int, default=600)
    p = command("probe", "value a hypothetical sample distinguishing two networks")
    p.add_argument("date")
    p.add_argument("state")
    p.add_argument("--records", type=int, default=100)
    p.add_argument("--weight", type=float, default=0.5)
    p = command("integrate", "screen three networks under a finite evaluation allowance")
    p.add_argument("date")
    p.add_argument("--budget", type=int, default=738)
    p = command("pool", "compare trade and self-service holding every office workload fixed")
    p.add_argument("date")
    p.add_argument("state")
    p.add_argument("--graph", choices=["acs20", "acs15", "none", "shuffle"], default="acs20")
    p.add_argument("--price", type=int, default=1002)
    p.add_argument("--seed", type=int, default=1701)
    p = command("switches", "list disagreements in the fixed historical study")
    p.add_argument("--against", choices=["local", "older", "half", "shuffle"], default="local")
    p.add_argument("--year", choices=["2025", "2026"])
    p.add_argument("--state")
    p.add_argument("--reveal", action="store_true")
    p = command("bands", "compare original and past-error workload intervals")
    p.add_argument("date")
    p.add_argument("state")
    p = command("stress", "search all feasible integer edits with fixed state margins")
    p.add_argument("date")
    p.add_argument("state")
    p.add_argument("--scale", choices=["relative", "survey"], default="relative")
    p.add_argument(
        "--ceiling", type=int, help="1/10000 units, default 1000 for relative and 10000 for survey"
    )
    p.add_argument("--world-only", action="store_true", help="export only a reversing World")
    p = command("rewire", "search a single marginal-preserving four-cell exchange")
    p.add_argument("date")
    p.add_argument("state")
    command("timeline", "list available release dates")
    p = commands.add_parser("serve", help="open a local studio server")
    p.add_argument("--data", type=Path, default=DATA)
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--host", choices=["127.0.0.1", "0.0.0.0"], default="127.0.0.1")
    args = ap.parse_args(argv)
    cmd = args.command
    try:
        if cmd == "serve":
            from .server import serve

            serve(args.host, args.port, directory=args.data)
            return
        if cmd == "export":
            from .portable import CASES, export

            chosen = args.case or CASES
            if args.data != DATA and not args.case:
                from .server import catalog

                chosen = [(catalog(args.data)["default"], "WA")]
            market = None
            if args.market:
                market = load_market(args.market)
            export(args.file, chosen, directory=args.data, market=market)
            return
        if cmd == "switches":
            from .switches import switches

            if args.data != DATA:
                raise ValueError("the switch index belongs only to the fixed study")
            result = switches(
                args.against,
                state=args.state.upper() if args.state else None,
                year=args.year,
                reveal=args.reveal,
            )
        elif cmd == "bands":
            from .bands import bands

            result = bands(args.date, args.state.upper(), directory=args.data)
        elif cmd == "stress":
            from .transport import stress
            from .world import Panel

            ceiling = (
                args.ceiling
                if args.ceiling is not None
                else (1000 if args.scale == "relative" else 10000)
            )
            result = stress(
                Panel(as_of(args.date, directory=args.data)),
                args.state.upper(),
                scale=args.scale,
                ceiling=ceiling,
            )
            if args.world_only:
                if not result["reversal"]:
                    raise ValueError("no reversing world under that ceiling")
                result = result["world"]
        elif cmd in ("pool", "rewire"):
            from .pool import simulate
            from .rewire import exchange, replay_exchange
            from .world import Panel

            panel = Panel(as_of(args.date, directory=args.data))
            if cmd == "rewire":
                x = exchange(panel, args.state.upper())
                result = {"witness": x, "replay": replay_exchange(panel, x) if x else None}
            else:
                result = simulate(
                    panel, args.state.upper(), graph=args.graph, seed=args.seed, price=args.price
                )
        elif cmd == "integrate":
            from .budget import integrate
            from .world import Panel

            result = integrate(Panel(as_of(args.date, directory=args.data)), args.budget)
        elif cmd == "probe":
            from .decision import challenge
            from .probe import design
            from .world import Panel

            x = challenge(Panel(as_of(args.date, directory=args.data)), args.state.upper())
            result = {"contrast": x["observation"], "sample": design(x, args.records, args.weight)}
        elif cmd == "advise":
            from .providers import Budget, Ollama, QwenGGUF, Session

            if args.provider == "llama" and args.binary is None:
                raise ValueError("need --binary for llama.cpp")
            model = (
                Ollama(args.model)
                if args.provider == "ollama"
                else QwenGGUF(args.binary, args.model)
            )
            x = issue(as_of(args.date, directory=args.data), args.state.upper())
            result = Session(model, Budget(timeout=args.timeout)).request(x)
        elif cmd == "stockroom":
            from .stockroom import plan

            result = plan(
                seed=args.seed,
                trial=args.trial,
                limit=args.limit,
                delay_percent=args.delay_percent,
                bay_rush_cents=args.bay_rush_cents,
                hill_rush_cents=args.hill_rush_cents,
                dispatch_cents=args.dispatch_cents,
                per_kit_cents=args.per_kit_cents,
                transfer_cents=args.transfer_cents,
            )
            if args.summary:
                result.pop("branches")
                result.pop("prefix")
        elif cmd == "council":
            from .council import council

            spec = load_market(args.file) if args.file else None
            result = council(
                spec, block_ratio=args.ratio, price_cents=args.price, budget=args.budget
            )
            if args.summary:
                for name in ("linked", "disconnected"):
                    result[name]["profile_count"] = len(result[name].pop("profiles"))
        elif cmd == "briefing":
            from .briefing import briefing, interview
            from .market import example

            spec = load_market(args.file) if args.file else example()
            result = interview(spec, args.agent, args.question) if args.agent else briefing(spec)
        elif cmd == "measurement":
            from .audit_design import design
            from .world import Panel

            result = design(
                Panel(as_of(args.date, directory=args.data)),
                args.state.upper(),
                records=args.records,
                cost_cents=args.cost_cents,
                weight=args.weight,
            )
            if args.summary:
                result["route_count"] = len(result.pop("routes"))
                result.pop("policy")
        elif cmd == "spins":
            from .spins import quench

            result = quench(
                sites=args.sites,
                graph=args.graph,
                coupling=args.coupling,
                field=args.field,
                time=args.time,
                steps=args.steps,
                noise=args.noise,
                seed=args.seed,
            )
            if args.summary:
                result["branches"] = {
                    key: {"loss": value["loss"], "coarse_loss": value["coarse_loss"]}
                    for key, value in result["branches"].items()
                }
        elif cmd == "market":
            from .market import example, simulate, validate

            spec, run = (
                read_market(args.file, budget=args.budget) if args.file else (example(), None)
            )
            if args.template:
                result = validate(spec).thaw()
            else:
                result = run if run is not None else simulate(spec, budget=args.budget)
            if args.summary and not args.template:
                trace = result.pop("trace")
                result["trace_id"] = trace["id"]
                result["checkpoint"] = trace["checkpoint"]
        elif cmd in ("noise", "depend"):
            from .dependence import depend
            from .quantum import paired_noise

            params = json.loads(args.file.read_text()) if args.file else {}
            if not isinstance(params, dict):
                raise ValueError("expected a JSON object")
            result = (depend if cmd == "depend" else paired_noise)(**params)
            if args.summary:
                trace = result.pop("trace")
                result["simulation"] = {k: trace[k] for k in ("calls", "seed", "draws", "id")}
        elif cmd == "bell":
            from .quantum import bell

            result = bell(dephase=args.dephase, shots=args.shots, seed=args.seed)
        elif cmd == "timeline":
            result = [r.source for r in releases(directory=args.data)]
        elif cmd == "frozen":
            raw = json.loads(args.file.read_text())
            result = replay(Checkpoint(canonical(raw["snapshot"]), raw["forecast_id"]))
        elif cmd == "publish":
            result = publish(args.date, args.file, db=args.db, directory=args.data)
        elif cmd == "resolve":
            result = inspect_open(args.file, directory=args.data, through=args.through)
        elif cmd == "advance":
            from .intake import advance

            result = advance(args.original, args.report, args.destination, directory=args.data)
        elif cmd == "verify":
            from .verification import read_record, verify_run

            result = verify_run(
                read_record(args.file),
                original=read_record(args.original) if args.original else None,
                directory=args.data,
            )
        elif cmd == "audit":
            if not args.file.is_file():
                raise ValueError("missing journal")
            result = Ledger.audit_file(args.file)
        else:
            state = args.state.upper()
            world = World.read(json.loads(args.world.read_text())) if args.world else World()
            origin = as_of(args.date, directory=args.data)
            if cmd == "cycle":
                result = cycle(
                    args.date, state, world, path=args.db, directory=args.data, through=args.through
                )
            elif cmd in ("issue", "replay"):
                x = issue(origin, state, world)
                if cmd == "issue":
                    result = {"forecast_id": x.id, "snapshot": x.thaw()}
                else:
                    result = replay(x, draws=args.draws, budget=args.budget)
            else:
                result = analyze(origin, state, world)
                if cmd == "report":
                    receipt = (
                        cycle(args.date, state, world, directory=args.data, through=args.through)
                        if args.reveal
                        else None
                    )
                    result = report(result, receipt)
        text = (
            result
            if isinstance(result, str)
            else json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
        )
        if args.out:
            with args.out.open("x", encoding="utf8") as f:
                f.write(text)
        else:
            print(text, end="")
    except (
        ValueError,
        TypeError,
        KeyError,
        OSError,
        sqlite3.Error,
        OverflowError,
        RecursionError,
    ) as exc:
        ap.error(str(exc))
