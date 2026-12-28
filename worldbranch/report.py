"""Reader-facing exports generated from one scenario and, optionally, a later settlement."""

from .geo import NAMES


def money(n):
    return ("−" if n < 0 else "") + "$" + format(abs(n), ",.2f")


def report(result, receipt=None):
    x = result["checkpoint"]
    c = result["challenge"]
    p = x["forecast"]
    t = x["terms"]
    r = x["origin"]
    name = x["name"]
    if receipt and result["id"] != receipt["forecast_id"]:
        raise ValueError("settlement is for another forecast")
    lines = [
        f"# {name} · week ending {r['week']}",
        "",
        f"**{'Reserve the block' if p['action'] == 'reserve' else 'Wait and use rush cover'}** "
        f"under the selected assumptions. Expected incremental cost is "
        f"{money(p['wait'])} for waiting and {money(p['reserve'])} for reserving.",
        "",
        f"The [advance release]({r['url']}) at {r['released_at']} reported {x['advance']:,} "
        "initial claims by liable state. The target is the following report’s first count "
        "for that same week by state of residence. The two measures can also differ because of revisions.",
        "",
        f"With {len(x['scenarios'])} matched historical shocks, the median is {p['median']:,.1f} "
        f"and the 10th to 90th percentile interval is {p['lo']:,.1f} to {p['hi']:,.1f}. "
        f"The probability of at least {x['cutoff']:,} records is {p['probability']:.1%}.",
        "",
        "## Conditional cost comparison",
        "",
        f"Regular capacity is {t['capacity']:,}. The office can buy {t['block']:,} slots at "
        f"{money(t['price_cents'] / 100)} each or pay {money(t['rush_cents'] / 100)} for each "
        f"overflow record. The [wage]({x['references']['wage']}) is documented. The workload, "
        "minutes per record and contract are assumptions. The decision cannot change an already "
        "filed claim. No effect on people or observed payroll is identified.",
        "",
        "| Routing | Net records | Expected saving from reserving | Action |",
        "|---|---:|---:|---|",
    ]
    if x["zero_fallback"]:
        lines[4] += " The published zero triggered a fallback to historical residence counts."
    if x["estimate_marker"]:
        lines[4] += " The advance table marks this state with an asterisk."
    for label, row in c["worlds"].items():
        lines.append(f"| {label} | {row['net']:+,.2f} | {money(row['gain'])} | {row['action']} |")
    lines.extend(
        [
            "",
            f"The latest [ACS table]({x['references']['2020']}) supplies acs20. "
            f"The [older table]({x['references']['2015']}) supplies acs15. Half passes half "
            "of modeled transfers. None and shuffle are controls. The routing is a proxy.",
            "",
            f"Reserving is strictly preferable above a net shift of {x['switch_shift']:+,.2f} "
            "records relative to local evidence.",
        ]
    )
    obs = c["observation"]
    if c["alternative"]:
        lines.extend(
            [
                "",
                f"**{c['alternative']} reverses the action.** In a mixture of the two worlds, "
                f"break-even puts {c['mixture_break_even']:.2%} probability on the selected world. "
                "This threshold is a sensitivity calculation.",
            ]
        )
    else:
        lines.extend(["", "No substantive alternative in the tested set reversed the action."])
    if obs:
        lines.extend(
            [
                "",
                "## What to measure",
                "",
                f"Compare excess filings linked from {NAMES[obs['work']]} liability to "
                f"{NAMES[obs['home']]} residence with matched ordinary weeks. The selected network implies "
                f"{obs['selected_count']:.1f} additional records along this route. The {c['compare']} "
                f"world implies {obs['other_count']:.1f}. Repeat over comparable shocks. "
                "An aggregate revision cannot establish the route.",
            ]
        )
    if c["probe"]:
        q = c["probe"]
        collection = " · ".join(
            f"{r['from']}–{r['through']} linked → {r['action']}" for r in q["rule"]
        )
        lines.extend(
            [
                "",
                f"With equal prior weights and {q['records']} independent excess records, "
                f"this hypothetical sample is worth {money(q['gross_value'])} before collection costs. "
                "This assumes an identifiable excess cohort and a binomial signal that only updates network weights. "
                "No such sample was observed.",
                "",
                collection + ".",
            ]
        )
    if c["exchange"]:
        ex = c["exchange"]
        lines.extend(
            [
                "",
                "## Fixed worker totals",
                "",
                f"A conditional four-cell exchange moving {ex['workers_per_cell']:,} workers per cell "
                f"changes the reservation saving to {money(ex['gain_after'])}. This preserves the "
                "support, diagonal and both margins. It is a sensitivity test.",
                "",
                "| Work | Home | Before | After |",
                "|---|---|---:|---:|",
            ]
        )
        lines.extend(
            f"| {e['work']} | {e['home']} | {e['before']:,} | {e['after']:,} |" for e in ex["cells"]
        )
    if "transport" in c:
        lines += [
            "",
            "## Simultaneous changes to the worker table",
            "",
            "Keep all work, home and diagonal counts and every positive corridor. "
            "Test integer changes on a grid of 0.01% of each cell’s scale.",
            "",
        ]
        for k, v in c["transport"].items():
            unit = "of each route count" if k == "relative" else "of each survey scale"
            if v["reversal"]:
                detail = (
                    f"First reversal at {v['level'] / 100:.2f}% {unit}. "
                    f"{len(v['world']['worker_changes'])} cells change. "
                    f"New saving {money(v['gain_after'])}."
                )
            else:
                detail = f"The action survives through {v['ceiling'] / 100:.0f}% {unit}."
            lines.append("- " + detail)
        lines += [
            "",
            "Survey scales use the root sum of squared county margins. "
            "The ranges are stress assumptions with no assigned probability.",
        ]
    if x["world"].get("worker_changes"):
        changes = x["world"]["worker_changes"]
        lines += [
            "",
            "## Reassigned worker counts",
            "",
            "The following integer edits preserve home and workplace totals and the diagonal.",
            "",
            "| Work | Home | Change |",
            "|---|---|---:|",
        ]
        lines.extend(f"| {u} | {v} | {m:+,} |" for u, v, m in changes)
    lines.extend(["", "## Settlement", ""])
    if receipt and receipt["status"] == "scored":
        s = receipt["settlement"]
        z = s["result"]
        lines.append(
            f"The [next report]({s['source']['url']}) gave {z['observed']:,} records. "
            f"Brier score {z['brier']:.4f}. Absolute error {z['absolute_error']:.1f}. "
            f"Regret under the assumed contract {money(z['regret'])}. "
            "The original was scored before this report was ingested in the replay."
        )
    else:
        lines.append("No outcome is included here.")
    lines.extend(
        [
            "",
            "## Evidence trail",
            "",
            f"Forecast digest \x60{result['id']}\x60.",
            "",
            f"Matched shock digest \x60{result['branches']['pairing']}\x60.",
            "",
            "Each link opens the report available on the date shown.",
            "",
        ]
    )
    lines.extend(
        f"- [{r['released_at'][:10]}]({r['url']}) for the week ending {r['week']}"
        for r in x["sources"]
    )
    return "\n".join(lines) + "\n"
