"""Typeset the empirical results from the numeric artifacts at their final precision."""

import json
from pathlib import Path

from worldbranch import World, as_of, issue
from worldbranch.geo import NAMES

RESULTS = Path(__file__).resolve().parents[1] / "results"


def row(*columns):
    return " & ".join(map(str, columns)) + r"\\"


def prob(x, digits=5):
    return f"{x:.{digits}f}".removeprefix("0")


def model_rows(data, names, *, saving=False):
    for key, label in names.items():
        d = data[key]
        cols = [
            label,
            prob(d["brier"]),
            f"{d['absolute']:.2f}",
            f"{100 * d['covered']:.1f}",
            f"{d['regret']:.2f}",
        ]
        if saving:
            x = d["saving"]
            cols.append(f"${x:.2f}$" if x < 0 else f"{x:.2f}")
        yield row(*cols)


def groups(data):
    labels = {
        "high": "High exposure",
        "low": "Lower exposure",
        "2025": "2025",
        "2026": "2026",
        "marked": "Starred advance",
        "zero": "Reported zero",
        "plain": "Other advances",
    }
    for k, label in labels.items():
        if k in ("2025", "marked"):
            yield r"\addlinespace"
        full, local = data[k]["network"], data[k]["local"]
        yield row(
            label,
            f"{full['n']:,}",
            f"{full['absolute']:.2f}",
            f"{local['absolute']:.2f}",
            prob(full["brier"], 4),
            prob(local["brier"], 4),
            f"{full['regret']:.2f}",
            f"{local['regret']:.2f}",
        )


def rectangle(data):
    case = next(i for i in data["examples"] if i["date"] == "2026-07-02" and i["state"] == "ID")
    for item in case["cells"]:
        work, home = NAMES[item["work"]], NAMES[item["home"]]
        a, b = item["before"], item["after"]
        yield row(f"{work} to {home}", f"{a:,}", f"{b:,}", f"${b - a:+,}$")


def cap_rows(data):
    for k in (0, 306, 738, 3978):
        v = data[str(k)]
        yield row(
            f"{k:,}",
            f"{v['spent']:.1f}",
            f"{v['certified']:,}",
            v["wrong"],
            f"{v['loss']:.2f}",
            f"{v['regret']:.2f}",
        )


def pending():
    origin = as_of("2026-12-23")
    for label, world in [
        ("State only", World(graph="none")),
        ("Half transfer", World(strength=0.5)),
        ("Full transfer", World()),
        ("Older commuting table", World(graph="acs15")),
        ("Drop Massachusetts to New Hampshire", World(edges=[["MA", "NH", 0.0]])),
    ]:
        d = issue(origin, "NH", world).thaw()
        f = d["forecast"]
        yield row(label, f"{d['net']:.2f}", f"${f['gain']:+.2f}$", f["action"].capitalize())


def tables(study):
    def result(name):
        return json.loads((RESULTS / name).read_text())

    main = {
        "history": "Residence history",
        "local": "State only",
        "network": "Full transfer",
        "older": "Older table",
        "half": "Half transfer",
        "shuffle": "Shuffled",
        "agents": "Raw cohort agents",
        "excess_agents": "Excess cohort agents",
    }
    subset = {
        "local": "State-only scenarios",
        "shift": "Full adjustment",
        "independent_agents": "Independent record moves",
        "first": "First answer alone",
        "direct": "Direct pair",
        "padded": "Direct pair with padding",
        "miro": "MiroFish/OASIS interviews",
    }
    sections = {
        "WorkloadRows": model_rows(study["main"], main, saving=True),
        "GroupRows": groups(study["groups"]),
        "WorkerRows": rectangle(result("rewiring.json")),
        "ScreenRows": cap_rows(result("screening.json")["2025-26"]),
        "DiagnosticRows": model_rows(result("matched.json")["methods"], subset),
        "PendingRows": pending(),
    }
    return "".join(
        "\\newcommand{\\" + name + "}{%\n" + "\n".join(rows) + "%\n}\n"
        for name, rows in sections.items()
    )
