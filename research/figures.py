"""Typeset vector figures directly in LaTeX. No network or third-party graphics package."""

from __future__ import annotations

import json

from worldbranch import Panel, as_of
from worldbranch.geo import DATA
from worldbranch.world import position

from .tables import tables


class Plot:
    def __init__(self, height):
        self.parts = [
            "\\begingroup\\setlength{\\unitlength}{1pt}\\sffamily\\footnotesize",
            r"\begin{picture}(436," + str(height) + ")",
        ]

    def text(self, x, y, label, align="", colour="dark"):
        self.parts.append(
            r"\put(%.3f,%.3f){\makebox(0,0)[%s]{\color{%s}%s}}" % (x, y, align, colour, label)
        )

    def line(self, x0, y0, x1, y1, col="rule", weight=0.45):
        if x0 == x1 or y0 == y1:
            w, h = abs(x1 - x0) or weight, abs(y1 - y0) or weight
            self.parts.append(
                r"\put(%.3f,%.3f){\color{%s}\rule{%.3fpt}{%.3fpt}}"
                % ((x0 + x1 - w) / 2, (y0 + y1 - h) / 2, col, w, h)
            )
            return
        self.parts.append(
            r"{\color{%s}\linethickness{%.2fpt}\qbezier(%.3f,%.3f)(%.3f,%.3f)(%.3f,%.3f)}"
            % (col, weight, x0, y0, (x0 + x1) / 2, (y0 + y1) / 2, x1, y1)
        )

    def dot(self, x, y, color="teal", size=6):
        for shade, diameter in (("white", size + 2), (color, size)):
            self.parts.append(
                r"\put(%.3f,%.3f){\color{%s}\circle*{%.1f}}" % (x, y, shade, diameter)
            )

    def finish(self, name):
        return (
            "%\n".join(["\\newcommand{\\" + name + "}{", *self.parts, r"\end{picture}\endgroup}"])
            + "\n"
        )


def frontier():
    p = Panel(as_of("2026-07-02"))
    c = p.contract("WA")
    base = p.local[position("WA")]

    def cost(x):
        return sum(c.gain(z + x) for z in base) / len(base)

    f = Plot(157)
    X = lambda x: 39 + (x - 120) * 12.4
    Y = lambda dollars: 34 + (dollars + 300) * 0.231
    for y in (-300, -200, -100, 0, 100):
        f.text(33, Y(y), "$%d$" % y, "r")
        f.line(X(120), Y(y), X(151), Y(y), "dark" if not y else "rule", 0.75 if not y else 0.45)
    f.text(39, 145, r"\textbf{Expected saving from reserving (USD)}", "l")
    for x in range(120, 151, 5):
        f.text(X(x), 21, str(x))
    f.text(231, 6, "Net workload shift (records)")
    points = sorted(
        {
            120.0,
            151.0,
            *(v - z for z in base for v in (c.capacity, c.capacity + c.block) if 120 < v - z < 151),
        }
    )
    for a, b in zip(points, points[1:]):
        f.line(X(a), Y(cost(a)), X(b), Y(cost(b)), "teal", 1.75)
    root = c.switch(base)
    for y in range(34, 102, 6):
        f.line(X(root), y, X(root), y + 3, "slate", 0.7)
    f.text(X(root) + 8, 63, r"Switch at", "l")
    f.text(X(root) + 8, 51, f"{root:.2f}", "l")
    from worldbranch import World

    for key, tag in [("acs20", "2016--20"), ("acs15", "2011--15")]:
        x = p.move(World(graph=key))[position("WA")]
        y = cost(x)
        f.dot(X(x), Y(y), "teal" if key == "acs20" else "copper", 7)
        f.text(
            X(x) - 7,
            Y(y) + (16 if key == "acs20" else 12),
            r"\textbf{" + tag + "}  $%+.2f$" % y,
            "r",
        )
    return f.finish("FrontierPlot")


def reliability(data):
    f = Plot(175)
    X = lambda p: 27 + p * 142
    Y = lambda p: 22 + p * 142
    for q in range(0, 101, 25):
        t = q / 100
        f.line(X(0), Y(t), X(1), Y(t))
        f.line(X(t), Y(0), X(t), Y(1))
        f.text(21, Y(t), str(q), "r")
        f.text(X(t), 9, str(q))
    f.line(X(0), Y(0), X(1), Y(1), "slate", 0.9)
    f.text(193, 156, r"\textbf{Forecast and observed frequency (\%)}", "l")
    for x, name in [(200, "Bin"), (259, "Cases"), (334, "Forecast"), (414, "Observed")]:
        f.text(x, 132, name, "l" if name == "Bin" else "r")
    for b in data["main"]["network"]["bins"]:
        y = 112 - 18 * b["bin"]
        f.dot(X(b["p"]), Y(b["rate"]), "teal", 7)
        for x, label in [
            (200, str(1 + b["bin"])),
            (259, format(b["n"], ",")),
            (334, "%.1f" % (100 * b["p"])),
            (414, "%.1f" % (100 * b["rate"])),
        ]:
            f.text(x, y, label, "l" if x == 200 else "r")
    f.line(194, 123, 416, 123)
    f.line(194, 30, 416, 30)
    f.text(194, 14, "Five bins, each 20 percentage points wide.", "l", "slate")
    return f.finish("ReliabilityPlot")


def allocations(data):
    f = Plot(158)
    rows = [
        ("fixed", "Rotating six"),
        ("random", "Random six"),
        ("information", "Information only"),
        ("range", "Range only"),
        ("equal", "Even split"),
        ("margin", "Margin only"),
    ]
    X = lambda v: 112 + (v + 5) * 24
    for x in range(-5, 6):
        f.line(X(x), 24, X(x), 137, "dark" if x == 0 else "rule", 0.65 if x == 0 else 0.45)
        if x % 2 == 0:
            f.text(X(x), 12, "$%d$" % x)
    f.text(232, 150, r"\textbf{Interaction rule minus comparator (USD)}")
    for j, (key, label) in enumerate(rows):
        y = 127 - 19 * j
        r = data["allocation"][key]["difference"]
        f.text(4, y, label, "l")
        a, b = X(r["lower"]), X(r["upper"])
        colour = "teal" if r["mean"] < 0 else "copper" if r["mean"] > 0 else "dark"
        if abs(a - b) > 0.001:
            f.line(a, y, b, y, colour, 1.3)
        for x in (a, b):
            f.line(x, y - 3, x, y + 3, colour, 0.8)
        f.dot(X(r["mean"]), y, colour)
        f.text(421, y, "$%+.2f$" % r["mean"] if r["mean"] else "$0.00$", "r")
    return f.finish("AllocationPlot")


def generate():
    study = json.loads((DATA / "study.json").read_text())
    return (
        "% Generated from the release ledger and the paired study.\n"
        + frontier()
        + reliability(study)
        + allocations(study)
        + tables(study)
    )


if __name__ == "__main__":
    print(generate(), end="")
