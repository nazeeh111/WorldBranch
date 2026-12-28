"""Enumerate, without looking at outcomes, decision changes between dated networks."""

from worldbranch import History, Panel, World, releases
from worldbranch.geo import STATES


def switches():
    history = History()
    for report in releases():
        history.observe(report)
        if len(history.pairs) < 26:
            continue
        panel = Panel(history.freeze())
        new = panel.move()
        old = panel.move(World(graph="acs15"))
        for i, s in enumerate(STATES):
            contract = panel.contract(s)
            gain = lambda shift: (
                sum(contract.gain(x + shift) for x in panel.local[i]) / len(panel.local[i])
            )
            a, b, c, d = map(gain, [new[i], old[i], new[i] * 0.5, 0])
            if len({x > 0 for x in (a, b, c, d)}) > 1:
                yield {
                    "release": report.released.isoformat(),
                    "state": s,
                    "new": a,
                    "old": b,
                    "half": c,
                    "none": d,
                    "strength": contract.switch(panel.local[i]) / new[i] if new[i] else None,
                }


if __name__ == "__main__":
    items = list(switches())
    cross = [r for r in items if (r["new"] > 0) != (r["old"] > 0)]
    print(len(items), len(cross))
    for r in sorted(cross, key=lambda r: -min(abs(r["old"]), abs(r["new"])))[:10]:
        print(r)
