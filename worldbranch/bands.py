"""Past-error adjustments to the published empirical intervals, scored in release order.

These optional overlays never replace a forecast or change its decision.
"""

from __future__ import annotations

from collections import defaultdict

from .archive import WEEK, History, releases
from .engine import digest, quantile
from .geo import DATA, STATES
from .world import Panel, position, routing

MODELS = ("network", "local")
RULES = ("raw", "office", "pooled", "status")


def correction(values):
    if len(values) < 4:
        return 0.0
    # ceil(0.8*(n+1)) with no floating-point boundary ambiguity.
    k = (4 * (len(values) + 1) + 4) // 5
    return sorted(values)[k - 1]


def interval_loss(lo, hi, actual):
    """80 percent central interval loss in count units. Smaller is better."""
    if lo > hi or lo < 0 or actual < 0:
        raise ValueError("unordered interval or negative count")
    return (hi - lo) + 10 * max(0, lo - actual, actual - hi)


class Errors:
    def __init__(self):
        self.values = defaultdict(list)
        self._offsets = {}
        self.mature = []
        self.last = None

    def add(self, frame, release):
        if frame["week"] + WEEK != release.week or (self.last and self.last >= release.at):
            raise ValueError("expected a new exact successor")
        for (s, model), record in frame["records"].items():
            actual = release.prior[position(s)]
            lo, hi = record["raw"]
            ratio = max(lo - actual, actual - hi) / record["scale"]
            for key in (
                (model, "office", s),
                (model, "pooled", "all"),
                (model, "status", record["quality"]),
            ):
                self.values[key].append(ratio)
        self._offsets.clear()
        self.mature.append([frame["panel"], release.source])
        self.last = release.at

    def overlay(self, s, model, quality, lo, hi):
        scale = max(1.0, (hi - lo) / 2)
        result = {"raw": [lo, hi], "quality": quality, "scale": scale, "history": {}}
        for rule, key in [("office", s), ("pooled", "all"), ("status", quality)]:
            group = (model, rule, key)
            if group not in self._offsets:
                self._offsets[group] = correction(self.values[group])
            offset = self._offsets[group] * scale
            # A negative residual multiple can contract a band to a point.
            offset = max(-(hi - lo) / 2, offset)
            result[rule] = [max(0.0, lo - offset), max(hi + offset, (lo + hi) / 2)]
            result["history"][rule] = {"count": len(self.values[group]), "adjustment": offset}
        return result


def forecasts(panel, past):
    origin = panel.origin.current
    day = origin.released.isoformat()
    data = {}
    shifts = panel.move()
    if past.last and past.last > origin.at:
        raise ValueError("calibration used a later report")
    for i, state in enumerate(STATES):
        q = "zero" if not origin.advance[i] else "marked" if origin.stars[i] else "plain"
        for name, d in (("local", 0.0), ("network", shifts[i])):
            series = [round(max(0.0, x + d), 9) for x in panel.local[i]]
            lo = quantile(series, 0.1)
            hi = quantile(series, 0.9)
            entry = past.overlay(state, name, q, lo, hi)
            entry["exposure"] = "high" if 1 - routing()[i][i] > 0.05 else "low"
            data[state, name] = entry
    return {
        "week": origin.week,
        "day": day,
        "panel": panel.id,
        "source": origin.source,
        "history_head": digest(past.mature),
        "reports": len(past.mature),
        "last_used": past.mature[-1][1] if past.mature else None,
        "records": data,
    }


def settled(frame, release):
    if frame["week"] + WEEK != release.week:
        raise ValueError("not the next report")
    for (state, model), record in frame["records"].items():
        y = release.prior[position(state)]
        for rule in RULES:
            a, b = record[rule]
            yield {
                "day": frame["day"],
                "state": state,
                "model": model,
                "rule": rule,
                "quality": record["quality"],
                "exposure": record["exposure"],
                "n": record["history"].get(rule, {}).get("count", 0),
                "lower": a,
                "upper": b,
                "actual": y,
                "width": b - a,
                "covered": int(a <= y <= b),
                "score": interval_loss(a, b, y),
                "origin": frame["source"]["document"],
                "outcome": release.document,
            }


def stream(through=None, directory=DATA, *, on_score=None):
    history = History()
    past = Errors()
    pending = None
    for release in releases(through, directory):
        if pending and pending["week"] + WEEK == release.week:
            if on_score is not None:
                for row in settled(pending, release):
                    on_score(row)
            past.add(pending, release)
        history.observe(release)
        if len(history.pairs) == 26:
            pending = forecasts(Panel(history.freeze()), past)
            yield pending


def bands(when, state, *, directory=DATA):
    position(state)
    latest = None
    for frame in stream(when, directory):
        latest = frame
    if not latest:
        raise ValueError("need at least 26 exact historical pairs")
    return extract(latest, state)


def extract(latest, state):
    return {
        **{k: v for k, v in latest.items() if k not in ("records", "week")},
        "label": "Exploratory count intervals from previously scored releases. No coverage guarantee.",
        "state": state,
        "models": {model: latest["records"][state, model] for model in MODELS},
    }
