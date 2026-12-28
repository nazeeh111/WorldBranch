"""Geographies in the federal table. Territories are used only for reconciliation."""

import csv
from pathlib import Path

DATA = Path(__file__).with_name("data")
DOL = "https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/"
CENSUS = "https://www.census.gov/data/tables/{0}/demo/metro-micro/commuting-flows-{0}.html"
WAGE = "https://www.bls.gov/oes/2022/may/oes434061.htm"
with (DATA / "states.csv").open(encoding="utf8") as f:
    ROWS = list(csv.DictReader(f))
NAMES = {r["state"]: r["name"] for r in ROWS}
STATES = tuple(s for s in NAMES if s not in {"PR", "VI"})
FIPS = {int(r["fips"]): r["state"] for r in ROWS}


def document_url(document):
    """The September 10 report was posted one directory up."""
    if document == "20260774":
        return "https://oui.doleta.gov/press/2026/052826.pdf"
    return (DOL.removesuffix("ui-claims/") if document == "20261503" else DOL) + document + ".pdf"
