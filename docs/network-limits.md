# How far must a worker table move?

The Washington example changes commuting vintage. The Idaho example asks a narrower question. Can a different network overturn the purchase **while preserving every workplace total, home total, within-state count and positive corridor** in the 2016–20 Census table?

Yes. One four-cell exchange requires a 12.47% change in its smallest cell. Allow simultaneous changes along several routes and an allowance of 7.33% per cell suffices. Every allocation at 7.32% or less preserves the original action on this grid. This follow-up goes beyond the single rectangle covered in the [paper](../output/pdf/claims.pdf). Both experiments keep all the release evidence and the wage contract fixed.

## Reproduce an edit

In **Network**, select Idaho on July 2, 2026. Choose **Apply edit** under **Change several routes together**, inspect the worker changes, and return to **Decision**. Save a copy of the world or replay it in a terminal.

```sh
python3 -m worldbranch stress 2026-07-02 ID --ceiling 732
python3 -m worldbranch stress 2026-07-02 ID --ceiling 733 --world-only -o edited.json
python3 -m worldbranch issue 2026-07-02 ID --world edited.json -o changed-lock.json
python3 -m worldbranch frozen changed-lock.json
python3 -m worldbranch report 2026-07-02 ID --world edited.json
```

The editable JSON contains a list named `worker_changes`. Each item is a workplace state, a home state and a signed whole-worker difference. The code checks the entire matrix before accepting it. The 88-cell Idaho example moves 1,070 workers between corridors and changes the mean gain from +$9.34 to about −$0.02. The objective minimizes the largest allowed relative edit. Other witnesses can move fewer workers or touch fewer cells at that same allowance.

## All 4,845 resolved decisions

Each row below is a separate calculation. No assertion is made that one table explains all reversals. A threshold is the first successful step on the indicated grid, conditional on the model. The step size is one part in 10,000. The last two columns give expected saving from reserving at the preceding allowance's most favorable bound and at the first feasible reversing witness. Positive values favor reserving.

| Office and origin | Scale of the allowance | First switch | Changed cells | Previous bound, USD | Witness, USD |
|---|---|---:|---:|---:|---:|
| ID 2026-07-02 | Cell count | 7.33% | 88 | +0.00114 | −0.01985 |
| TN 2025-07-03 | Cell count | 7.74% | 163 | +0.00697 | −0.02260 |
| TN 2025-07-03 | Survey scale | 19.19% | 128 | +0.02082 | −0.00755 |
| ID 2026-07-02 | Survey scale | 57.26% | 47 | +0.01693 | −0.00406 |
| WV 2025-11-20 | Survey scale | 99.68% | 95 | +0.00430 | −0.00327 |

No other case switched through 10% of cell count or 100% of the survey scale. The comparisons are deliberately extreme. In particular, a network selected to cross the threshold does not measure actual migration, a posterior filing assignment or a probability of changing the action.

## What the survey numbers mean

The public [ACS workbooks](data.md#commuting) include the number of workers and a margin of error for each reported county pair. For one state-to-state corridor take the square root of the sum of squared published county margins. The [Census worked examples](https://www2.census.gov/programs-surveys/acs/tech_docs/accuracy/2021_ACS_Accuracy_Document_Worked_Examples.pdf#page=4) discuss this approximation and the covariance terms it omits. The [agency's guidance](https://www.census.gov/help/topics/faq.do-i-need-to-consider-the-margins-of-error-when-comparing-acs-estimates.html) explains the importance of sampling variation. We use the result as a **stress scale** only. The joint covariance is unknown. A box formed this way has no claimed simultaneous confidence level. The survey estimates concern workers. They do not measure a network of actual benefit claims.

[Counts of county pairs, sums of squares and sums](../worldbranch/data/precision.csv) preserve the integer inputs to both the scale calculation and a more conservative sum-of-margins diagnostic. Both geographic sorts of the newer table contained 119,161 in-panel county rows. After aggregation, the counts, sums and sums of squares agreed in all 2,320 populated state cells. The older table has 135,760 included pairs and 2,380 populated state cells. Only the newer uncertainty scale enters this test. The following commands use the [original cached workbooks](data.md).

```sh
python3 -m research.precision cache/acs rebuilt-precision.csv
cmp rebuilt-precision.csv worldbranch/data/precision.csv
python3 -m research.network_limits replay-limits.json
cmp replay-limits.json results/network-limits.json
```

## Why the search works

Write $F_{uj}$ for workers from workplace $u$ to home $j$. The shift of a focal home $i$ depends on incoming excess and the focal workplace’s outflow. Row totals and the diagonal are fixed, so that outflow cannot change. Each worker added in cell $(u,i)$ changes the focal shift by $s_u$, defined as excess at workplace $u$ divided by its row total. The objective for a proposed table $F'$ is linear.

$$
\Delta d_i=\sum_u s_u (F'_{ui}-F_{ui}).
$$

For a reservation, minimize that shift. For waiting, maximize it. In either case maximizing the signed change suffices because expected reservation savings never decrease with workload. The feasible set expands at every larger allowance. Integer floors use exact division or integer square roots. Dollar comparisons use the SDK’s tolerance of $10^{-9}$.

1. **Cheap bound.** Temporarily ignore all other home columns. Move allowable focal workers from the lowest-valued workplaces to the highest. This optimizes the relaxed column by an exchange argument. If the bound preserves the action, compensation elsewhere cannot reverse it.
2. **Feasible table.** Rows and columns form the two sides of a flow graph. Increasing a cell uses capacity from its row to its column. Decreasing a cell uses the reverse direction. Outside the focal column the search routes compensating units along alternating paths. Each augmentation uses a whole number of workers. No route can lose its last worker or create a new corridor.
3. **Optimality.** Any difference between two feasible tables is a circulation, decomposable into directed cycles. Only cycles passing through the focal column can improve the objective. Each profitable simple cycle must leave it at a donor and return through a strictly more valuable receiver. The solver exhausts these improvements. A separate verifier reconstructs every remaining capacity from the final counts and checks reachability from every eligible donor. No such path means no better table exists at the tested allowance.
4. **Smallest grid level.** Binary search retains a successful level and an unsuccessful preceding level. For each published reversal the preceding bound alone rules out a switch. A fresh full-network forecast on the returned world checks the winning table and both cost branches.

The [machine-readable results](../results/network-limits.json) include the original and edited forecast digests, the preceding certificate, the worker edits and the paired-trace digest. [Tests](../tests/test_limits.py) compare against exhaustive enumeration on small tables, including a six-cell cycle with no possible four-cell exchange. These checks address the integer optimization. They do not validate the behavioral assumptions.
