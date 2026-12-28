"""Read the fixed historical index without exposing outcomes by default."""

import json

from .geo import DATA, STATES


def switches(comparator="local", *, state=None, year=None, reveal=False):
    atlas = json.loads((DATA / "switches.json").read_text(encoding="utf8"))
    if comparator not in atlas["comparators"]:
        raise ValueError("unknown comparator")
    if state is not None and state not in STATES:
        raise ValueError("unknown state")
    if year not in ("2025", "2026", None):
        raise ValueError("expected 2025 or 2026")
    dates = {d for d in atlas["dates"] if not year or d.startswith(year)}
    selected = []
    for case in atlas["changes"]:
        if case["day"] not in dates or comparator not in case["comparisons"]:
            continue
        if state and case["state"] != state:
            continue
        if not reveal:
            case = {k: v for k, v in case.items() if k not in {"settled", "resolved", "outcome"}}
        selected.append(case)
    n = len(dates) * (1 if state else len(STATES))
    result = {
        "label": "Retrospective index at the published contract. Selected for disagreement.",
        "comparator": comparator,
        "denominator": n,
        "changes": len(selected),
        "cases": selected,
    }
    if reveal:
        values = [t["settled"]["saving_from_switch"] for t in selected]
        result["review"] = {
            "helped": sum(x > 0 for x in values),
            "hurt": sum(x < 0 for x in values),
            "tied": sum(x == 0 for x in values),
            "conditional_total": round(sum(values), 2),
            "per_decision": sum(values) / n,
        }
    return result
