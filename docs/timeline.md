# Should Hill send meal kits to Bay?

At the end of day 2, Bay has no kits and Hill has eight. Bay expects a rush tomorrow. Hill expects one the following day. Should Hill send up to six surplus kits to Bay before its own delivery arrives?

Run the [example](../examples/stockroom.py) from the checkout with Python 3.11 or later. The second command cuts the shipment limit to three and raises the chance of a late delivery.

```sh
python3 -m examples.stockroom
python3 -m worldbranch stockroom --limit 3 --delay-percent 80 --summary
```

## Decide using the first two days

The [model](../worldbranch/stockroom.py) assigns equal weight to each integer in a store's daily order range. Orders vary independently across stores and days. Hill's truck delay is independent of demand. All orders, prices and probabilities are hypothetical.

| Day 3 shipment limit | Assumed chance of delay | Mean cost to keep | Mean cost to reroute | Cheaper policy |
|---|---:|---:|---:|---|
| 6 kits | 50% | $96.00 | $84.00 | Send, saving $12.00 |
| 6 kits | 80% | $108.60 | $118.20 | Keep, saving $9.60 |
| 3 kits | 80% | $108.60 | $116.40 | Keep, saving $7.80 |

Each row uses all **192 possible order sequences** after the same day 2 checkpoint. The calculation pairs each sequence with both delivery schedules and both decisions. It weights the schedules by the specified delay probability. A positive gain favors rerouting. Ties favor keeping stock.

## Follow one possible future

The default replay shows these orders. Read each pair as Bay / Hill.

| Day | 1 | 2 | 3 | 4 | 5 |
|---|---:|---:|---:|---:|---:|
| Orders | 3 / 3 | 3 / 3 | 9 / 2 | 2 / 9 | 2 / 3 |

1. **Day 3.** Hill fills two local orders and can send six kits. This avoids six $10 rush purchases at Bay. The courier charges $6 plus $1 per kit. Bay's $3 payment to Hill per kit cancels in the combined account. The depot sends eight kits to Bay and sixteen to Hill that evening.
2. **Day 4.** Bay's truck arrives. If Hill's does too, sending the six kits costs $42 over five days versus $90 for keeping them. If Hill's truck is late, Hill buys nine rush kits instead of three. Six extra purchases at $12 each erase the $48 saving and add $24.
3. **Day 5.** Any delayed shipment arrives. The late schedule costs $150 if Hill sent the kits and $126 if it kept them. Opening stock and scheduled deliveries are prepaid. Unused kits expire without credit.

The [tests](../tests/test_stockroom.py) compare all 3,072 five-day order sequences with independent cost formulas. For the 192 sharing these first two days, Bay always needs at least six kits on day 3 and Hill can always spare six. Absolute costs vary, but the $48 saving and $24 loss hold throughout.

**What would distinguish the schedules?** Compare Hill's receiving scan with the start of day 4 service. For the earlier decision, use past scans from comparable shipments to assess the chance of delay. With six kits and the default prices, expected costs tie at a delay probability of two thirds. The example supplies no estimate of that probability.

## Edit, inspect and replay

Omit `--summary` for the full JSON. In Python, `value` compares future possibilities. Each entry in `branches` contains one sampled path from the common checkpoint. The following code inspects each day's activity and verifies that an edited plan can resume from its exported checkpoint.

```python
import json
from worldbranch import Checkpoint
from worldbranch.simulation import Simulation
from worldbranch.stockroom import plan, step

case = plan(limit=3, delay_percent=80)
print(case["value"])
for name, branch in case["branches"].items():
    for event in case["prefix"] + branch["events"]:
        row = event["observation"]
        print(name, event["tick"], row["orders"], row["moved"], row["rush"])

loaded = json.loads(json.dumps(case))
assert plan(**loaded["params"]) == loaded
frame = loaded["checkpoint"].copy()
saved_id = frame.pop("id")
checkpoint = Checkpoint.freeze(frame)
assert checkpoint.id == saved_id
sim = Simulation(step, model=frame["model"])
branch = loaded["branches"]["late_reroute"]
sent = sim.run(checkpoint, branch["action"], steps=1)
assert sent.state["truck"] == {"Bay": 8, "Hill": 16}
finish = sim.run(sent.checkpoint, branch["action"], steps=2)
assert finish.id == branch["id"]
```

| Integer inputs | Allowed values |
|---|---|
| `limit`, `delay_percent` | 0–6 kits and 0–100 percent |
| `bay_rush_cents`, `hill_rush_cents`, `dispatch_cents`, `per_kit_cents`, `transfer_cents` | 0–1,000,000 cents each. Only a nonempty shipment incurs a dispatch fee. |
| `seed`, `trial` | 0–4,294,967,295. Change either to draw a new history and illustrative future. |

A `null` delay threshold means there is no unique tie between 0% and 100%. A `null` dispatch threshold means no kits move or even free dispatch would leave rerouting more expensive. The trace uses two shared steps and three per branch, saving six calls. The separate enumeration for `value` uses the same daily rules.

## Write your own step

1. **Choose a clock.** Define the order of receipts, service and dispatch. For a repair queue, keep open jobs, incoming parts and cumulative charges in a JSON dictionary.
2. **Separate decisions from shocks.** Write `step(state, action, clock)`. Mutate the private state and return an observation dictionary. Use `clock.index(5, "workshop", "arrivals")` for a draw from 0 through 4. The seed, trial, tick, actor and event identify the draw. For recorded work, look up volumes by tick and workshop.
3. **Check the balance.** Yesterday's queue plus arrivals must equal completions plus today's queue. Check that splitting a run preserves its result. Change the model name when the rules change.

Use trusted Python functions. The [simulation API](../worldbranch/simulation.py) limits callback counts. A callback controls its own computation and file access.
