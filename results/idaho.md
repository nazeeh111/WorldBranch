# Idaho · week ending 2026-06-27

**Reserve the block** under the selected assumptions. Expected incremental cost is $859.46 for waiting and $850.12 for reserving.

The [advance release](https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20261132.pdf) at 2026-07-02T12:30:00Z reported 768 initial claims by liable state. The target is the following report’s first count for that same week by state of residence. The two measures can also differ because of revisions.

With 26 matched historical shocks, the median is 778.2 and the 10th to 90th percentile interval is 760.6 to 794.4. The probability of at least 777 records is 53.8%.

## Conditional cost comparison

Regular capacity is 706. The office can buy 106 slots at $8.02 each or pay $12.03 for each overflow record. The [wage](https://www.bls.gov/oes/2022/may/oes434061.htm) is documented. The workload, minutes per record and contract are assumptions. The decision cannot change an already filed claim. No effect on people or observed payroll is identified.

| Routing | Net records | Expected saving from reserving | Action |
|---|---:|---:|---|
| selected | +10.68 | $9.34 | reserve |
| acs20 | +10.68 | $9.34 | reserve |
| acs15 | +11.87 | $23.61 | reserve |
| half | +5.34 | −$54.90 | wait |
| none | +0.00 | −$119.14 | wait |
| shuffle | +6.31 | −$43.27 | wait |

The latest [ACS table](https://www.census.gov/data/tables/2020/demo/metro-micro/commuting-flows-2020.html) supplies acs20. The [older table](https://www.census.gov/data/tables/2015/demo/metro-micro/commuting-flows-2015.html) supplies acs15. Half passes half of modeled transfers. None and shuffle are controls. The routing is a proxy.

Reserving is strictly preferable above a net shift of +9.90 records relative to local evidence.

**half reverses the action.** In a mixture of the two worlds, break-even puts 85.46% probability on the selected world. This threshold is a sensitivity calculation.

## What to measure

Compare excess filings linked from Oregon liability to Idaho residence with matched ordinary weeks. The selected network implies 10.3 additional records along this route. The half world implies 5.1. Repeat over comparable shocks. An aggregate revision cannot establish the route.

With equal prior weights and 100 independent excess records, this hypothetical sample is worth $0.00 before collection costs. This assumes an identifiable excess cohort and a binomial signal that only updates network weights. No such sample was observed.

0–2 linked → wait · 3–100 linked → reserve.

## Fixed worker totals

A conditional four-cell exchange moving 446 workers per cell changes the reservation saving to −$0.02. This preserves the support, diagonal and both margins. It is a sensitivity test.

| Work | Home | Before | After |
|---|---|---:|---:|
| WA | ID | 19,942 | 20,388 |
| WA | CA | 4,668 | 4,222 |
| OR | ID | 5,898 | 5,452 |
| OR | CA | 3,576 | 4,022 |

## Simultaneous changes to the worker table

Keep all work, home and diagonal counts and every positive corridor. Test integer changes on a grid of 0.01% of each cell’s scale.

- First reversal at 7.33% of each route count. 88 cells change. New saving −$0.02.
- First reversal at 57.26% of each survey scale. 47 cells change. New saving −$0.00.

Survey scales use the root sum of squared county margins. The ranges are stress assumptions with no assigned probability.

## Settlement

The [next report](https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20261188.pdf) gave 773 records. Brier score 0.2899. Absolute error 5.2. Regret under the assumed contract $44.11. The original was scored before this report was ingested in the replay.

## Evidence trail

Forecast digest `47741f17dcfb070e1ff21f90e922293ac31d4292cb15bb9c18c4491da56b91b0`.

Matched shock digest `446982df7cdeeb9d3b360ff41737a71a6ac3a7a815b12ca5ce7f4e7082c74bc0`.

Each link opens the report available on the date shown.

- [2025-12-31](https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20251646.pdf) for the week ending 2025-12-27
- [2026-01-08](https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20260037.pdf) for the week ending 2026-01-03
- [2026-01-15](https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20260098.pdf) for the week ending 2026-01-10
- [2026-01-22](https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20260107.pdf) for the week ending 2026-01-17
- [2026-01-29](https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20260153.pdf) for the week ending 2026-01-24
- [2026-02-05](https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20260179.pdf) for the week ending 2026-01-31
- [2026-02-12](https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20260215.pdf) for the week ending 2026-02-07
- [2026-02-19](https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20260269.pdf) for the week ending 2026-02-14
- [2026-02-26](https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20260322.pdf) for the week ending 2026-02-21
- [2026-03-05](https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20260394.pdf) for the week ending 2026-02-28
- [2026-03-12](https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20260435.pdf) for the week ending 2026-03-07
- [2026-03-19](https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20260478.pdf) for the week ending 2026-03-14
- [2026-03-26](https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20260572.pdf) for the week ending 2026-03-21
- [2026-04-02](https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20260585.pdf) for the week ending 2026-03-28
- [2026-04-09](https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20260596.pdf) for the week ending 2026-04-04
- [2026-04-16](https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20260617.pdf) for the week ending 2026-04-11
- [2026-04-23](https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20260659.pdf) for the week ending 2026-04-18
- [2026-04-30](https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20260674.pdf) for the week ending 2026-04-25
- [2026-05-07](https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20260712.pdf) for the week ending 2026-05-02
- [2026-05-14](https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20260727.pdf) for the week ending 2026-05-09
- [2026-05-21](https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20260765.pdf) for the week ending 2026-05-16
- [2026-05-28](https://oui.doleta.gov/press/2026/052826.pdf) for the week ending 2026-05-23
- [2026-06-04](https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20260789.pdf) for the week ending 2026-05-30
- [2026-06-11](https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20260815.pdf) for the week ending 2026-06-06
- [2026-06-18](https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20261013.pdf) for the week ending 2026-06-13
- [2026-06-25](https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20261092.pdf) for the week ending 2026-06-20
- [2026-07-02](https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20261132.pdf) for the week ending 2026-06-27
