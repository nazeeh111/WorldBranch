"""Export a self-contained, offline book of real SDK runs. No browser-side statistical replica."""

from __future__ import annotations

import json
import re
from base64 import b64encode
from pathlib import Path

from .archive import as_of
from .audit_design import design
from .bands import extract, stream
from .briefing import briefing
from .decision import analyze, worlds
from .engine import canonical
from .geo import DATA
from .ledger import cycle
from .market import example, validate
from .pool import simulate
from .quantum import bell, paired_noise
from .report import report
from .server import STATIC, catalog, council_examples, present, present_circuit
from .spins import quench
from .stockroom import presets
from .world import Panel, World

CASES = (
    ("2026-07-02", "WA"),
    ("2026-12-23", "NH"),
    ("2025-07-03", "TN"),
    ("2026-07-02", "ID"),
    ("2025-02-06", "NY"),
)


def build(cases=CASES, *, directory=DATA, market=None):
    book = {"catalog": catalog(directory), "cases": {}, "audit": {}}
    if market is not None:
        book.update(openMarket=True, market=validate(market).thaw(), referenceMarket=example())
    else:
        book["market"] = example()
    if not cases:
        raise ValueError("choose at least one case")
    for day, state in cases:
        panel = Panel(as_of(day, directory=directory))
        if panel.origin.current.released.isoformat() != day:
            raise ValueError("select a release date")
        for price in (5, 25, 100):
            book["audit"][f"{day}/{state}/{price}"] = design(panel, state, cost_cents=price)
        variants = {}
        # Include concrete stress witnesses only when this origin has them.
        pending = list(worlds(World()).items())
        for label, w in pending:
            if label == "selected":
                continue
            result = analyze(panel, state, w)
            if label == "acs20":
                tests = result["challenge"]["transport"].copy()
                tests["rectangle"] = result["challenge"]["exchange"]
                for name, v in tests.items():
                    if v and v.get("world"):
                        pending.append((name, World.read(v["world"])))
            receipt = cycle(day, state, w, directory=directory)
            variants[label] = {
                "run": present(result),
                "settle": {
                    k: receipt[k]
                    for k in ("case", "mode", "status", "forecast_id", "settlement", "order")
                },
                "report": report(result),
                "scored_report": report(result, receipt),
            }
        variants["pool"] = {
            g: simulate(panel, state, graph=g) for g in ("acs20", "acs15", "none", "shuffle")
        }
        book["cases"][day + "/" + state] = variants
    book["bands"] = {}
    chosen = {day for day, state in cases}
    for data in stream(max(chosen), directory):
        if data["day"] in chosen:
            for day, state in cases:
                if day == data["day"]:
                    book["bands"][day + "/" + state] = extract(data, state)
    book["switches"] = json.loads((DATA / "switches.json").read_text())
    book["stockroom"] = [present_circuit(run) for run in presets()]
    book["briefing"] = briefing(book["market"])
    book["council"] = council_examples()
    book["spins"] = [
        present_circuit(quench(**params))
        for params in [
            {},
            {"graph": "ring"},
            {"graph": "off"},
            {"sites": 4, "time": 5.0, "steps": 50},
            {"sites": 4, "time": 5.0, "steps": 4, "field": 2.0, "coupling": 2.0},
        ]
    ]
    book["bell"] = [present_circuit(bell(dephase=q, shots=128)) for q in (0, 0.08, 0.25, 0.40, 0.5)]
    book["noise"] = []
    for label, edit in (
        ("Shared phase flips", {}),
        ("Independent errors", {"joint": 0.0144}),
        ("No decoder", {"decode": []}),
        ("Mixed X and Z errors", {"errors": "xz"}),
    ):
        book["noise"].append({"name": label, "run": present_circuit(paired_noise(**edit))})
    extra = DATA / "comparisons.json"
    if extra.exists():
        book["extra"] = json.loads(extra.read_text())
    study = DATA / "study.json"
    if study.exists():
        book["study"] = json.loads(study.read_text())
    return book


def inline(book):
    notice = (STATIC / "type" / "LICENSE.txt").read_text()
    css = "/* " + notice + " */\n" + (STATIC / "studio.css").read_text()

    def font(match):
        blob = b64encode((STATIC / match[1]).read_bytes()).decode("ascii")
        return f"url(data:font/woff2;base64,{blob})"

    css = re.sub(r"url\((type/[-\w]+\.woff2)\)", font, css)
    icon = b64encode((STATIC / "mark.svg").read_bytes()).decode("ascii")
    source = (
        (STATIC / "index.html")
        .read_text()
        .replace('href="mark.svg"', f'href="data:image/svg+xml;base64,{icon}"')
    )
    source = source.replace(
        '<link rel="stylesheet" href="studio.css">', "<style>" + css + "</style>"
    )
    payload = canonical(book).replace("<", r"\u003c")
    source = source.replace(
        "<!--offline-->", f'<script type="application/json" id="book">{payload}</script>'
    )
    for name in (
        "stockroom.js",
        "measurement.js",
        "spins.js",
        "council.js",
        "reversals.js",
        "market.js",
        "noise.js",
        "studio.js",
    ):
        js = (STATIC / name).read_text().replace("</script", r"<\/script")
        source = source.replace(f'<script src="{name}"></script>', "<script>" + js + "</script>")
    return source


def export(path, cases=CASES, *, directory=DATA, market=None):
    payload = inline(build(cases, directory=directory, market=market))
    with Path(path).open("x", encoding="utf8") as f:
        f.write(payload)
