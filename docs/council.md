# When the buyer saves and everyone pays more

Open **Agent council**. Start with all five offices waiting, select the $7.75 offer and inspect New York. It can cut its own bill by **$532.04** by reserving. Lenders lose $1,108.00 in net credits, so the combined bill **rises $575.96**. Switch off trading, keeping every workload fixed, to see why this happens.

The [New York example](builder.md) uses 26 historical workload scenarios and the four largest modeled suppliers. Each office can buy a block of 15% of regular capacity, rounded to a whole slot with ties to even and at least one slot. The buyer setting and single block from World builder are replaced by these five choices. At a common price of $8.02, everyone waits in the linked equilibrium. Without trade only New York buys. The same shocks drive all 32 order combinations in both networks, for 1,664 clearing evaluations per price.

## Find a price that aligns incentives

| Price per slot | Stable orders with trading | Lowest group bill with trading |
|---|---|---|
| $0.01 to $7.52 | New York buys | New York buys |
| $7.53 to $7.95 | New York buys | Everyone waits |
| $7.96 to $1,000 | Everyone waits | Everyone waits |

Every other office waits throughout this example. In isolation the two criteria agree at every allowed price, switching together between $8.39 and $8.40. The comparisons assume a contract in which fees go outside the group. Transfer payments between offices cancel, while handling consumes resources. These are hypothetical accounts. Actual authority to trade and actual prices are unknown.

From the $7.75 offer, **Try this offer** selects $7.96, the nearest whole-cent price at which at least one equilibrium also minimizes the group bill. This is a threshold test. It does not show that raising prices creates value. A change to $7.52 also aligns incentives, with different purchases. The two criteria compare orders at a given price.

For each joint order $k$, the expected group bill $B_k$ at a new price $p$ equals

$$
B_k(p)=B_k(p_0)+Q_k(p-p_0).
$$

$Q_k$ is the number of slots reserved under that order. The trading rule uses the same loads and supplies regardless of price once everyone has chosen. For the group optimum, intersect the integer price ranges where $B_k(p)$ is no greater than every competing joint bill. For a pure Nash equilibrium, check each office's own bill against the single alternative obtained by changing its own bit. The result [includes ties](../worldbranch/council.py) and covers every whole cent through $1,000. A single-office **strict** buying limit can exclude a tie. The full stability range includes it.

**Apply all replies** lets every office with a strictly better individual option change at once. The response path stops at a pure equilibrium or reports the first repeated order. A cycle can coexist with an equilibrium elsewhere. The group minimum always exists within the enumerated choices.

## Take your own market to council

1. In **World builder**, apply the workload CSV or JSON. Choose **Open in agent council**. The market may have two to eight offices. The one-buyer builder accepts up to twelve.
2. Change the price and block percentage, then inspect different order combinations. Editing council settings leaves the builder's applied world intact.
3. Download the offer. Custom downloads include the original world and all recomputed orders. For the Python commands, use **Save world** in the builder as the input. The SDK also records a digest of the world.

```sh
python3 -m worldbranch council examples/market.json --price 775 --summary
python3 -m worldbranch council examples/market.json --ratio 0.17 --price 731
python3 -m unittest tests.test_council tests.test_prices
```

The full run contains `linked.profiles` and `disconnected.profiles`. Each profile key uses one bit per office, in the supplied order. A 1 means reserve. `price_ranges` gives inclusive endpoints in cents for private stability, group minimum and both. A null range means no admissible price qualifies. Fields prefixed with `weighted_` are unrounded integer numerators, with `weight` as denominator. All action comparisons use those integers. The [local browser solver](../worldbranch/static/council.js) shares the one-buyer clearing code. The [tests](../tests/test_prices.py) check it against the SDK and compare the ranges with reruns around each boundary on small markets.
