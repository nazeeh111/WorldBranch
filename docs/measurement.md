# Which observation is worth buying?

Open New Hampshire on December 23, 2026. In **Network**, use the original forecast and scroll to **Should we pay for evidence?** Switch the cost per record, try linked and other observations, undo a draw or export the full policy. A draw here is hypothetical. The tool takes no personal data.

The original network favors reserving by $105.24. Halving the transfers favors waiting by $90.47. Say the two are equally plausible and these are the only possibilities. Reserving then has a $7.38 expected advantage. Perfect knowledge of the network would be worth at most $45.23. The study has no measured prior for these networks.

| Fee per record | Best route with early stopping | Mean records | Mean cost | Net value | Best fixed-size design |
|---|---|---:|---:|---:|---|
| $0.05 | Massachusetts → New Hampshire | 74.83 | $3.74 | $9.68 | 100 on the same route, $8.51 net |
| $0.25 | Vermont → New Hampshire | 20.87 | $5.22 | $1.26 | Buy no sample |
| $1.00 | None | 0 | $0 | $0 | Buy no sample |

For example, at 25 cents the Vermont route has only 27 eligible draws. Under the two models a record has a 2.80026% or 1.40013% chance of being linked to New Hampshire. **One linked record** doubles the odds of the full-strength model, giving it two thirds of the weight. Many misses favor half strength. Always buying all 27 would lose $0.28 on average. Stopping when more information cannot pay changes that conclusion. This result values a measurement under the stated assumptions. It does not settle the forecast.

```sh
python3 -m worldbranch measurement 2026-12-23 NH --cost-cents 25 --summary
python3 -m worldbranch measurement 2026-12-23 NH --weight 0.7 --records 50
```

## Decision rule

Pick one workplace-to-home route before sampling. A hit means a linked excess filing on that route. The number sampled cannot exceed 100 or the integer part of the modeled workplace excess, whichever is smaller. After $n$ independent draws and $h$ hits, multiply each network's prior by $p^h(1-p)^{n-h}$ using its own link probability $p$. Normalize those weights. Let $g$ be the updated mean saving from reserving, $q$ the probability of the next hit and $c$ the price of one record in dollars. The best continuation value relative to waiting satisfies

$$
V(n,h)=\max\bigl(0,\ g,\ -c+qV(n+1,h+1)+(1-q)V(n+1,h)\bigr).
$$

At the cap only the first two choices remain. The net value of the plan is $V(0,0)$ minus the value of the best action without sampling. Ties favor stopping and then waiting. [The solver](../worldbranch/audit_design.py) uses integer likelihood weights for the nine-decimal gains and rates supplied by the forecast. It checks every eligible incident route, every fixed size including zero and every feasible stopping state. Output ranges are inclusive. [The tests](../tests/test_audit_design.py) compare small problems against all ordered paths.

## What would be needed in practice

Use aggregated counts from an authorized linkage of liable state and residence with an ordinary-week comparison. Public aggregate totals cannot identify those transitions. The calculation supposes one can distinguish excess filings, draw independently and update only the network weight. Sampling without replacement, imperfect linkage, delays or a signal that also changes expected workload within each network would require a different observation model. No such records were obtained. The [open cohort](../results/open-2026-12-23.jsonl) is unchanged.
