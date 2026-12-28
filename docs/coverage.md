# Can past misses improve the workload range?

The full network's central 80% range covered 68.32% of held-out outcomes. Grouping earlier errors by the status of the current advance gave 80.14% coverage and a mean width of 170.29 claims, up from 118.24. Flagged cases required much more uncertainty. **The empirical intervals and all decisions in the original paper are unchanged.**

| Method | Coverage | Mean width | Interval score | Flagged coverage | Flagged width |
|---|---:|---:|---:|---:|---:|
| Full transfers, original | 68.32% | 118.24 | 368.42 | 7.3% | 114.65 |
| Full, office history | 80.25% | 179.25 | 368.50 | 14.5% | 168.21 |
| Full, all past cases | 79.75% | 157.16 | 366.11 | 10.9% | 151.52 |
| Full, same flag | 80.14% | 170.29 | 356.65 | 76.4% | 1,447.33 |
| Local, original | 74.61% | 118.24 | 311.29 | 9.1% | 114.65 |
| Local, office history | 80.45% | 145.45 | 317.02 | 10.9% | 139.42 |
| Local, all past cases | 79.75% | 133.33 | 310.64 | 9.1% | 129.08 |
| Local, same flag | 80.12% | 146.97 | 300.99 | 76.4% | 1,463.62 |

The interval score charges the width plus ten times the distance outside the nearest endpoint for a miss. It penalizes padding the interval indiscriminately. Lower is better. The factor ten is twice the reciprocal of the 20% target miss rate. See [Bracher et al.](https://arxiv.org/abs/2005.12881) for interval scoring.

## What changed

For each of 4,845 resolved office-weeks, estimate separate corrections for the state-only and full-network models using prior errors only. Start the calibration history after 26 mature pairs. Each exact successor first scores the outstanding intervals, then contributes its errors to future adjustments. All offices at a time share the same publication cutoff. Missing weeks contribute no scores. New results never overwrite previously issued forecasts.

Write $L$ and $U$ for the raw central interval, $y$ for its subsequent residence count and $s=\max(1,(U-L)/2)$ for its scale. Save the signed miss

$$
z=\max(L-y, y-U)/s .
$$

A negative value means the outcome was inside. For a new case with $n$ prior errors, let $q$ be the value of rank $\lceil 0.8(n+1)\rceil$ in ascending order. With fewer than four errors, use zero. Adjust the new lower and upper bounds outward by $qs$. If this is negative, let the range contract to at most a point. Truncate the lower limit at zero. The raw count median and the staffing rule never change.

Three sets of past errors are compared. Use errors for the same office, for every office, or for all offices sharing the advance status. The last group separates starred estimates, printed zeros and ordinary positive inputs. These fields are known at issue. The zero case has too little history and retains the raw range. [Romano, Patterson and Candès](https://arxiv.org/abs/1905.03222) motivate adjustment by previous interval misses. Here the forecasts, dependence and reporting process vary over time. We do not assume exchangeability or claim formal coverage. [Gibbs and Candès](https://arxiv.org/abs/2106.00170) discuss difficulties under changing distributions.

## Where to be cautious

- The 55 starred advances span 30 publication dates. Full-network coverage increased from 4 of 55 to 42 of 55, with a more than twelvefold increase in mean width. Printed flags have varying meanings. The sample gives little guidance for novel reporting disruptions.
- After adjusting by flag, coverage was 76.9% in offices with greater exposure to interstate work and 81.6% elsewhere. The corresponding state-only numbers were 81.2% and 79.6%. Good pooled performance can hide differences between groups.
- For full transfers the change in mean interval score was −11.77 claims. The descriptive four-week block interval runs from −22.61 to −1.07. Local forecasts had a lower score both before and after adjustment. This diagnostic was chosen after the original undercoverage was visible. No correction for multiple comparisons is applied.
- Even when a count range improves, the probability of exceeding a decision threshold can still be wrong. These overlays do not recalibrate Brier probabilities, infer causal effects or change costs.

## Reproduce

```sh
python3 -m worldbranch bands 2025-01-08 WA
python3 -m research.calibration build/calibration
cmp build/calibration/bands.json results/bands.json
python3 -m unittest tests.test_bands
```

The [per-release history and summaries](../results/bands.json) and [38,760 scored intervals](../results/bands.csv.gz) let a reader inspect the date, cohort size, width, error and outcome. The CLI accepts an offset-aware timestamp to test either side of an embargo. The studio shows the full-transfer reference intervals on **Timeline** even when a different branch is selected. Use **Experiments** to compare every rule.
