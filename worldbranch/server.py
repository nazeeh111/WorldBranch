"""Read-only JSON API and static files for the local studio. No provider endpoint."""

from __future__ import annotations

import json
import mimetypes
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .archive import WEEK, as_of, releases
from .decision import analyze, issue
from .engine import canonical
from .geo import DATA, NAMES, STATES
from .ledger import cycle
from .quantum import Register, bell, paired_noise
from .report import report
from .world import Panel, World, position

STATIC = Path(__file__).with_name("static")
LIMIT = 32768


@lru_cache(maxsize=1)
def catalog(directory=DATA):
    docs = list(releases(directory=directory))
    rows = [r.source for r in docs]
    dates = []
    pairs = 0
    for previous, current in zip(docs, docs[1:]):
        pairs += int(previous.week + WEEK == current.week)
        if pairs >= 4:
            dates.append(current.source)
    if not dates:
        raise ValueError("the studio needs four released week pairs")
    available = [c["released_at"][:10] for c in dates]
    custom = Path(directory).resolve() != DATA.resolve()
    return {
        "states": {s: NAMES[s] for s in STATES},
        "dates": dates,
        "updated": custom,
        "default": "2026-07-02" if not custom and "2026-07-02" in available else available[-1],
        "world": World().encode(),
        "first": rows[0],
        "total": len(rows),
    }


@lru_cache(maxsize=24)
def panel(day, directory=DATA):
    if day not in {r["released_at"][:10] for r in catalog(directory)["dates"]}:
        raise ValueError("choose a dated release")
    return Panel(as_of(day, directory=directory))


def overview(p, w):
    current = p.move(w)
    old = p.move(World(graph="acs15"))
    new = p.move()
    result = []
    for i, s in enumerate(STATES):
        c = p.contract(s, w)

        def gain(d):
            return sum(c.gain(x + d) for x in p.local[i]) / len(p.local[i])

        g = gain(current[i])
        result.append(
            {
                "state": s,
                "advance": p.advance[i],
                "capacity": c.capacity,
                "gain": g,
                "net": current[i],
                "older": gain(old[i]),
                "full": gain(new[i]),
                "half": gain(0.5 * new[i]),
                "local": gain(0),
            }
        )
    return result


def present(result):
    """Carry exact checkout bytes through JS, whose number type merges 1.0 with 1."""
    lock = {"forecast_id": result["id"], "snapshot": result["checkpoint"]}
    return {**result, "files": {"lock": canonical(lock), "replay": canonical(result["branches"])}}


def present_circuit(result):
    return {**result, "file": canonical(result)}


@lru_cache(maxsize=1)
def council_examples():
    from .council import council

    return {**council(), "offers": [council(price_cents=775), council(price_cents=725)]}


def dispatch(route, options, directory=DATA):
    if not isinstance(options, dict):
        raise ValueError("expected object")
    if route == "stockroom":
        from .stockroom import plan

        return present_circuit(plan(**options))
    if route == "spins":
        from .spins import quench

        return present_circuit(quench(**options))
    if route == "briefing":
        from .briefing import briefing

        return briefing(options)
    if route == "audit-design":
        from .audit_design import design

        return design(
            panel(options["date"], directory),
            options["state"],
            cost_cents=options.get("cost_cents", 5),
            records=options.get("records", 100),
            weight=options.get("weight", 0.5),
        )
    if route == "bell":
        return present_circuit(bell(**options))
    if route == "noise":
        return present_circuit(paired_noise(**options))
    if route == "circuit":
        reg = Register.zero(options["qubits"]).run(options["gates"])
        return {"amplitudes": reg.dump(), "probabilities": reg.probs()}
    if route == "pool":
        from .pool import simulate

        return simulate(
            panel(options["date"], directory),
            options["state"],
            graph=options.get("graph", "acs20"),
            price=options.get("price", 1002),
            seed=options.get("seed", 1701),
        )
    if route == "bands":
        from .bands import bands

        p = panel(options["date"], directory)
        if len(p.origin.pairs) < 26:
            return {"status": "warming up"}
        return bands(options["date"], options["state"], directory=directory)
    if route == "budget":
        from .budget import integrate

        return integrate(panel(options["date"], directory), options.get("budget", 738))
    if route not in {"run", "settle", "report", "portfolio"}:
        raise ValueError("unknown operation")
    day = options["date"]
    state = options["state"]
    position(state)
    w = World.read(options.get("world", {}))
    p = panel(day, directory)
    if route == "run":
        return present(analyze(p, state, w))
    if route == "portfolio":
        return overview(p, w)
    if options.get("id") != issue(p, state, w).id:
        raise ValueError("original changed, reload its forecast")
    if route == "settle":
        rec = cycle(day, state, w, directory=directory)
        return {k: rec[k] for k in ("case", "mode", "status", "forecast_id", "settlement", "order")}
    settled = cycle(day, state, w, directory=directory) if options.get("reveal") is True else None
    return {"text": report(analyze(p, state, w), settled)}


class Handler(BaseHTTPRequestHandler):
    server_version = "WorldBranch"
    directory = DATA

    def send(self, body, status=200, mime="application/json"):
        payload = body if isinstance(body, bytes) else canonical(body).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
        )
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/api/catalog":
            return self.send(catalog(self.directory))
        if path == "/api/switches":
            return self.send((DATA / "switches.json").read_bytes())
        if path == "/api/council":
            return self.send(council_examples())
        if path == "/api/market":
            from .market import example

            return self.send(example())
        if path == "/api/extra":
            file = DATA / "comparisons.json"
            return self.send(file.read_bytes() if file.exists() else {})
        if path == "/api/study":
            file = DATA / "study.json"
            return self.send(file.read_bytes() if file.exists() else {"status": "pending"})
        if path == "/":
            path = "/index.html"
        file = (STATIC / path.lstrip("/")).resolve()
        if not file.is_relative_to(STATIC.resolve()) or not file.is_file():
            return self.send({"error": "not found"}, 404)
        return self.send(
            file.read_bytes(), mime=mimetypes.guess_type(str(file))[0] or "application/octet-stream"
        )

    def do_POST(self):
        if (
            not self.path.startswith("/api/")
            or self.headers.get_content_type() != "application/json"
        ):
            return self.send({"error": "expected JSON"}, 415)
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= LIMIT:
                return self.send({"error": "body size outside limit"}, 413)
            result = dispatch(self.path[5:], json.loads(self.rfile.read(size)), self.directory)
            self.send(result)
        except (ValueError, TypeError, KeyError, OverflowError, RecursionError) as e:
            self.send({"error": str(e)[:200]}, 400)


def serve(host="127.0.0.1", port=8765, *, directory=DATA):
    root = Path(directory).resolve()
    catalog(root)

    class Studio(Handler):
        directory = root

    with ThreadingHTTPServer((host, port), Studio) as server:
        print(f"WorldBranch at http://{host}:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
