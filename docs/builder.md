# Build a capacity market

Open **World builder** in the offline HTML or self-hosted studio. This workspace recomputes a network locally. You can bring a new decision, change the assumptions and save the resulting world without calling a model. The main claims desk and its original forecasts stay untouched.

## Try the New York case

1. Start with the [editable example](../examples/market.json). The buyer decides whether to reserve 2,560 slots at $8.02 each. Each uncovered record costs $12.03.
2. Notice the different answers under connected service and isolation. The buyer saves $159.16 in expectation by waiting with the routes open. In isolation the buyer saves $954.38 by ordering.
3. Remove the New Jersey link. Reserving now saves $618.71. Undo that edit, then remove Connecticut alone. The gain is $45.86. Removing Pennsylvania or Massachusetts alone leaves the recommendation unchanged.
4. Compare the buyer and all-agent accounts. A price received by one seller is paid by another office. The model counts only the actual handling charge as a system cost. The model predicts no gain to society beyond the specified accounts.
5. **Save world** downloads the applied inputs. **Save run** also includes every trade in the four main branches and each single-link test result. Reopen the run with **Load file** to recalculate and check every recorded value before accepting the world. A match verifies the calculation under the file's assumptions.
6. To let every participant choose, send the applied world to [Agent council](council.md). It replaces the single block with a percentage of each office's own capacity. Test where private incentives agree with the group minimum.

This example uses the [February 6, 2025 publication](https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20250170.pdf). It selects the four largest simulated suppliers to New York from the 51-office clearing and keeps only their direct links to New York. Scenario loads use the full-network model before taking the five-office subset. Capacity limits use the workplace-to-residence shares from the [2016–20 ACS table](https://www.census.gov/data/tables/2020/demo/metro-micro/commuting-flows-2020.html). Loads and limits round to whole units. The Service pool page uses 51 offices with fractional workloads. That larger calculation gives a different saving. Neither exchange was observed.

## Start with your own data

```sh
python3 -m worldbranch market --template -o my-market.json
python3 -m worldbranch market my-market.json --summary
python3 -m worldbranch market my-market.json -o my-run.json
```

```python
import json
from pathlib import Path
from worldbranch import market

spec = json.loads(Path("my-market.json").read_text())
run = market(spec, budget=8000)
print(run["worlds"]["linked"]["buyer"])
print(run["trace"]["checkpoint"])
```

For a guided edit, choose **Edit world**. Give the decision a question, issue time in UTC and evidence note. Set capacity and rush price for each agent. Renaming an agent preserves its workload column and trade links. For a new agent, enter one explicit load that applies across all current scenarios. Use the CSV importer to vary that load by date. Remove connected routes before removing an agent. **Preview changes** shows the effect before **Apply world** updates the working copy.

Choose **Load file** in the builder for a local JSON document, or paste your edits in the JSON editor and press **Apply JSON**. You can change the example's buyer, block size and price directly. Each accepted edit creates a working copy. Undo keeps the most recent 24 copies in browser memory. Download a copy before closing or refreshing. Keep private material out of public reports.

| Field | Meaning |
|---|---|
| `schema` | Use `worldbranch.market/1`. |
| `title` and `evidence` | Plain printable text. Document sources and distinguish observations from assumptions. The application cannot authenticate the contents of these fields. |
| `issued` | Decision time as UTC, including seconds and the final Z. |
| `buyer`, `block`, `slot_cents` | One existing agent, additional capacity and its per-unit fee. The entire block is paid for. |
| `agents` | Two through twelve agents, each with a unique short `name`, available regular `capacity` and emergency `rush_cents` per unit. |
| `links` | Zero through 48 unique directed offers in clearing order. Supply `seller`, `customer`, `units`, `price_cents` and `cost_cents`. A zero limit disables the link. Price must exceed handling cost and be lower than the customer's rush rate. |
| `scenarios` | One through 80 rows. Give each a unique `id`, `observed` and `released` UTC timestamps, integer `weight` from 1 to 100, and a `load` array ordered like `agents`. Do not use a later outcome as a workload scenario. |
| `seed` | An integer from 0 to 4,294,967,295 that rotates trial order identically for all actions. All weighted rows are used exactly once per branch. |

The two timestamps on each example shock refer to the historical advance and its subsequent revision. The scenario is the result of applying that historical revision pattern to the information at issue. Inputs with observation after release or release after issue are rejected. Users remain responsible for source provenance. A valid timestamp cannot show that the evidence existed then.

## Make a portable study

```sh
python3 -m worldbranch export team.html --market my-market.json --case 2025-02-06 NY
```

This offline file opens on your market with calculated participant answers. It includes your evidence text, every workload row, the selected claims case and its historical settlement if available. Review the inputs before sharing. The export accepts an applied world or a complete **Save run** download. The latter must pass [local replay](replay.md). Reopen the book and choose **Open in agent council** for the joint orders. **Restore New York** there restores the built-in example. The builder keeps your original market.

## Paste a workload table

Choose **Paste CSV**. Use the exact header shown for the current agents. The example below fits the default market. The numbers are hypothetical.

```csv
id,observed,released,weight,NY,NJ,CT,PA,MA
ordinary,2025-01-15T12:00:00Z,2025-01-16T12:00:00Z,3,17000,12000,4000,16500,8100
surge,2025-01-22T12:00:00Z,2025-01-23T12:00:00Z,1,20800,13800,4700,16000,9700
```

Add an evidence note. **Preview CSV** checks the dates, workloads and price rules. Inspect the first row, peak loads and predicted order before choosing **Apply workloads**. This replaces the scenario rows and evidence note. The current agents, issue time and routes stay in place. An unfinished edit must be applied or explicitly discarded before another change replaces it. Saving a world exports only applied values.

## Ask a simulated participant

Choose a participant and a question. Each reply describes that office's account in the run. For a concrete workload, follow **Inspect this workload**. The built-in world carries a complete interview offline. Edited offline worlds can answer two account questions locally. On a self-hosted installation **Load full interview** sends the applied world to your own server to compute the additional answers. The local CLI can generate them without a server.

```sh
python3 -m worldbranch briefing examples/market.json --agent NJ --question pay
python3 -m worldbranch briefing examples/market.json --agent NY --question test
```

The [interview code](../worldbranch/briefing.py) uses deterministic templates and trade traces. It supplies no participant testimony or independent evidence. These replies are separate from the [measured language-model interviews](boundary.md).

## What is priced

Each buyer first uses its regular capacity and any purchased block. A seller can lend only idle regular slots. No resale is permitted. At each link, service is the minimum of the remaining seller capacity, customer shortfall and route limit. All remaining work incurs the customer's rush price. Agents take the stated prices as given. No attempt is made to find a social optimum, solve for bargaining behavior or infer a causal effect from these assumptions.

Money and quantities in the JSON are integers. Costs returned by `market` are in **cents**, including fractional cents when averaged over weights. The primary claims API reports dollars. `gain` is the weighted cost of waiting minus the weighted cost of ordering. Ties favor waiting. `probability` measures how often ordering wins strictly. The two regret fields compare either constant choice with the better action in each possible scenario. `threshold` is a break-even weight on complete connectivity versus isolation when they disagree. Assigning a probability to those networks needs independent evidence.

Four main branches and two evaluations per deleted route use $(4+2L)N$ clearing calls for $L$ links and $N$ scenarios. The example uses 312. The [Python version](../worldbranch/market.py) records the checkpoint digest and matched trace. The [offline engine](../worldbranch/static/market.js) exposes the same accounts and decisions. Run `python3 -m unittest tests.test_market` with Node installed to compare every trial of the public example and thirty generated networks. For other processes, define a [custom kernel](../examples/warehouse.py) with independent named shocks and use the same SDK.
