# WorldBranch

**Which connections change the decision?** Replay a weekly staffing forecast with only the evidence published by that date. Reserve overflow capacity or pay as demand arrives. Compare the two costs on identical shocks. Change a network, a route or a price and find the point where the answer switches.

[Download the studio](https://github.com/nazeeh111/WorldBranch/releases/download/v0.1.0/casebook.html) · [Python wheel](https://github.com/nazeeh111/WorldBranch/releases/tag/v0.1.0) · [Washington replay](results/washington.md) · [Open forecast](results/new-hampshire.md) · [Paper](output/pdf/claims.pdf) · [TeX bundle](output/claims-arxiv.zip) · [How it works](docs/model.md) · [Reproduce](docs/reproduce.md) · [13 Codex tools and local models](docs/providers.md) · [Source data](docs/data.md)

This is a self-hosted research studio and a Python SDK. The first world models 50 US states and the District of Columbia. Its target is the next report’s count of initial unemployment claims by residence. Staffing costs are illustrative and no intervention effect on claimants is identified.

[![In Washington the expected saving crosses zero between two commuting assumptions. The switch occurs at 143.45 additional records.](docs/decision.png)](results/washington.md)

**Washington, July 2, 2026.** The newer commuting table favors waiting by $135.02. The older one favors reserving by $7.30. Raising the reservation price one cent per slot removes that advantage. [Inspect the costs and the next report](results/washington.md).

## Start locally

Use Python 3.11 or later with the IANA time-zone database. Run from the checkout. The core requires no downloads, model service or keys.

```sh
python3 -m worldbranch serve
```

Open [the studio](http://127.0.0.1:8765/). Switch the network from 2016–20 to 2011–15, then inspect the paired shocks under **Branches**. Try **Score original** to reveal the next report. To work without a server, download the [offline casebook](https://github.com/nazeeh111/WorldBranch/releases/download/v0.1.0/casebook.html) and open it locally. The same file is in [the checkout](output/casebook.html). It includes five cases, an editable market, joint orders, replayable branch histories and three quantum experiments. The self-hosted studio also computes new cases across the archive.

| Explore | First experiment |
|---|---|
| [Network](docs/measurement.md) | In New Hampshire, change the cost of a hypothetical record from five to 25 cents. The best place to look moves from Massachusetts to Vermont. |
| [Agent council](docs/council.md) | Offer $7.75 per slot. New York can save $532.04 while raising the group's bill by $575.96. Find the nearest price where incentives agree. |
| [World builder](docs/builder.md) | Paste dated workloads, ask a simulated participant who pays, then remove a route and replay the saved run. |
| [Stockroom](docs/timeline.md) | Resume day two. A late delivery can turn a $48 saving into a $24 loss. Check all 192 possible continuations. |
| [Quantum network](docs/quantum.md) | Pulse one spin and track its neighbor. Remove all links or refine the time step to test the conclusion. |

## Find a reversal

Open **Reversals** to filter by office, year, month and comparison. Across 4,845 resolved decisions, 95 distinct cases change for at least one of four routing controls. Choose **2011–15 flows** for the two measured-network disagreements. Select one to inspect expected gains before revealing the outcome. The denominator includes the unchanged decisions, even when the list is empty.

```sh
python3 -m worldbranch switches --against older
python3 -m worldbranch switches --against local --state WA --reveal
```

## Bring your own decision

Choose **World builder** in the casebook or studio. Choose **Edit world** to set the question, agents, prices and routes. Preview dated workloads from a CSV. The builder checks release times, pays each seller once and shows which routes change the order. Save the edited world and replay it outside the studio. [Builder guide](docs/builder.md) · [Example JSON](examples/market.json)

```sh
python3 -m worldbranch market examples/market.json --summary
python3 -m worldbranch council examples/market.json --price 775 --summary
python3 -m worldbranch briefing examples/market.json --agent NJ --question pay
```

Use `python3 -m worldbranch export team.html --market market.json` to open a new offline study on a saved market. The file contains the inputs. For a complete **Save run** download, `python3 -m worldbranch verify market-run.json` [checks every result](docs/replay.md) in the Python SDK.

## Replay from the terminal

```sh
python3 -m worldbranch report 2026-07-02 WA --reveal
python3 -m worldbranch issue 2026-07-02 WA -o original.json
python3 -m worldbranch frozen original.json -o branches.json
python3 -m worldbranch verify branches.json --original original.json
python3 -m worldbranch cycle 2026-07-02 WA --db replay.sqlite
python3 -m worldbranch analyze 2026-12-23 NH --world examples/half.json
python3 -m worldbranch resolve results/open-2026-12-23.jsonl
```

An ISO date means the end of that Eastern day. A timestamp needs an offset. The Washington report at 12:30 UTC contains 5,629 advance filings. The next report gives 5,671 by residence for the same week. Both actions see the same 26 historical shocks. The journal locks a single original per state and week, records its score and then ingests the release, atomically. Running the same cycle twice reuses the original. Use separate journals for independent exercises.

To ingest one report into a new archive, run `python3 -m worldbranch advance original.json 20261188 july-replay` after issuing the Washington original above. Open the resulting prefix with `python3 -m worldbranch serve --data july-replay`. The [one-report guide](docs/data.md#add-one-release) also covers local source files, prospective scoring and recovery.

## Use the SDK

```python
from worldbranch import World, analyze, as_of, issue, replay

origin = as_of("2026-12-23T13:30:00Z")
original = issue(origin, "NH")
print(original.thaw()["forecast"])
print(replay(original)["gain"])  # expected dollars saved by reserving
print(analyze(origin, "NH")["challenge"]["observation"])
edited = World(edges=[["MA", "NH", 0.0]])
print(issue(origin, "NH", edited).thaw()["forecast"]["action"])
```

A network is an assumption about where excess filings might appear in the residence report. The case above switches to waiting after removing one link. Query linked, aggregated liability and residence records to test that assumption. The [51 timestamped originals](results/open-2026-12-23.jsonl) are still open.

For a multi-day process, [fork a stockroom after day two](docs/timeline.md). Intervene on day three and resume either shipment schedule from its saved checkpoint. The SDK gives each branch the same named shocks even when the decisions change which draws are used.

Use [a custom warehouse kernel](examples/warehouse.py) to branch a different process. The [state-vector example](examples/circuit.py) and `python3 -m worldbranch bell` use a classical CPU to simulate small circuits. The workforce model uses no quantum hardware or quantum explanation of behavior.

## Keep the individual rates, change the interaction

In the [paired-error lab](docs/dependence.md), both wires have a 12% error rate. Under independence, protecting one wire saves 0.0712 loss units. When errors coincide 10% of the time, the same intervention costs 0.10 more. The studio finds the 5% break-even rate, simulates both actions on matched noise and shows which measurement distinguishes the worlds. Edit a circuit or use the same calculation for two redundant suppliers.

```sh
python3 -m worldbranch spins --sites 4 --time 5 --steps 50 --summary
python3 -m worldbranch noise examples/noise.json --summary
python3 -m worldbranch depend examples/backup.json --summary
```

## Three ways to challenge a choice

| Scenario | Try it |
|---|---|
| Hold every row, column and within-state count fixed | [Idaho](results/idaho.md) flips after four cells each change by 446 workers. One fewer worker per cell leaves it unchanged. [Allow edits on multiple routes](docs/network-limits.md) and an allowance of 7.33% per route suffices. The studio can apply and undo each edit. |
| Hold every workload fixed and allow borrowing | In the **Service pool**, select New York on February 6, 2025. Let idle offices sell slots and see who gains when the buyer changes its order. These trades are hypothetical. |
| Value a measurement before collecting it | For New Hampshire, run `python3 -m worldbranch probe 2026-12-23 NH`. Under the two specified worlds, the illustrative sample of 100 costs more than it is worth if collecting it would cost over $13.51. |

## What held up

The 47 switches relative to the state-only forecast helped in 20 cases and hurt in 27 across 95 release dates. Mean absolute error increased from 52.54 to 59.84 claims. Mean conditional regret fell from $31.92 to $31.64 but its paired interval includes zero. With 738 scenario evaluations per release, prioritizing interaction-sensitive decisions beat fixed rotation and random selection. Spreading work evenly and targeting small decision margins both did better. A [separate interval check](docs/coverage.md) lifted full-network coverage from 68.3% to 80.1% by learning from earlier misses. Flagged cases required much wider intervals. See the [machine-readable results](worldbranch/data/study.json) and [release ledger](results/chronology.csv).

```sh
python3 -m unittest discover -v
python3 -m research.evaluate scratch-results
python3 -m worldbranch export my-cases.html
```

In a [restricted MiroFish and OASIS comparison](docs/reproduce.md#optional-fresh-model-calls), the second estimate matched the first in all 48 cases with a peer post, compared with 38 without it. The [first answer alone](results/matched.json) reproduced every communicating forecast. All language-model regret in the sample came from a single Maryland decision. This tests a specific interview path and local model. In a separate [second-opinion replay](docs/second-look.md), allocating 12 extra direct calls changed no actions, and fixed rotation had lower count error than targeting interactions. The [methods challenge](reviews/methods.md) identified a tie-breaker that reproduced all adaptive selections. See the [rerun](reviews/methods-disposition.md).

A [follow-up on 23 matched pairs](docs/boundary.md) focused on cases where plausible networks disagree. Another 230 local calls produced no purchase changes from direct or shared second opinions. A prompt-length control changed three. Its best allocation tied a simple decision-margin rule. These experiments and the simulation labs extend the [independently challenged paper](reviews/accepted.md). The paper reports the original study.

The application binds to loopback by default. Keep it behind your own authentication boundary when sharing. The [AGPL-3.0 license](LICENSE) covers the code. The [data notes](docs/data.md) identify the federal sources and font license.
