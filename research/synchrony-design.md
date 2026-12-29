# Does the timing of other offices' workloads change a purchase?

This retrospective extension reuses the [claims panel](protocol.md). Earlier results on the same releases are public. The following choices precede this extension's outcome analysis. No untouched holdout or prospective registration is claimed.

## Freeze one market per office and release

- Include all 50 states and DC at each 2025–26 origin in the released archive, with 26 mature week pairs. Freeze all forecasts before consulting the next release. Score only an exact one-week advance in reference week. Then admit that report to history. Preserve both missing and pending outcomes. Keep these simulated purchases separate from the public prospective locks.
- Each office takes a turn as the only buyer. Use the four other states with the highest 2016–20 Census shares of their workplace populations living in the buyer's state, among the 51 modeled offices. Break ties by postal code. This ordering and the eligibility graph precede demand. Consider each five-office market in isolation. No joint promise of capacity to 51 buyers is implied.
- Use the [service model](../worldbranch/pool.py) for predicted loads under full commuting transfers. Round to whole units, ties to even. Use the median of eight mature residence counts rounded to even as regular capacity. The buyer can buy the usual 15% block, rounded from that same unrounded median. Transfers are limited to the seller's regular capacity times the workplace share, rounded to even, and to idle slots after own demand. Sellers never buy. Use cents per slot of 802 reserved, 802 handling, 1,002 traded and 1,203 rush. These are assumed, with every internal payment credited to the seller.
- Each buyer scenario can be paired with any joint four-seller scenario. Both sides keep their 26 equally weighted counts. Reordering scenarios represents uncertainty in contemporaneous co-movement. It makes no claim that a matched week literally shifted.

## Forecast before settlement

For each of 676 pairs, clear both actions under identical loads. Count all 1,352 evaluations and two optimization problems per forecast, including those left open. Positive mean buyer savings from buying a block imply reserve. A tie means wait.

1. Keep the historical pairing. Independently mix the buyer and the four-seller bundle as a comparison.
2. Find the lowest and highest feasible mean savings at fixed marginals. Report when actions differ and when both signs occur strictly. For a deterministic minimax-regret decision compare the worst expected regret of waiting, the positive part of the upper endpoint, with that of reserving, the negative part of the lower endpoint in absolute value. The comparator knows the coupling but must choose before the shock.
3. As a simpler control, ignore the exchange when forecasting the purchase. Use the same rounded buyer loads. Apply all decisions to the same five-office settlement with trade.
4. Report sensitivity to hypothetical prices of 682 and 922 cents as well as 802. Check which markets could reverse anywhere on the integer grid of 1 through 1,202 cents by subtracting the block fee difference from every gain. Never select the primary price from the results.
5. To illustrate an extreme disagreement, pick the strict reversal with the largest smaller absolute endpoint at 802 cents. Break ties by earliest release then postal code. If none qualifies, use the largest such margin attainable with an alternative integer price and state that price prominently. Examples are selected on forecast quantities alone.

## Compare the policies

The next report's first residence counts for the same week supply a separate five-office load vector. Clear both actions again with the frozen terms. Charge these two evaluations separately. Prices and trades remain hypothetical even though the counts come from a subsequent report. Measure mean buyer regret against the cheaper realized action, and mean five-office bill differences against always waiting. Compare changes to the historical pairing, separating wins, losses and ties.

For the historical and independent forecasts, score the probability that reserving strictly reduces the buyer's bill. Report Brier scores, five equal-width probability bins and their weighted absolute calibration gap. Report results separately above and at or below a 5% out-of-state residence share of the buyer's workplace population. Compare paired mean buyer regret using the [same four-week block resampling](evaluate.py) as the original study. Intervals are descriptive. Offices share releases, informative overlap and sometimes the same sellers.

A forecast of a coupling's extreme value does not predict its actual probability. Any selected reversal is conditional. Couplings may differ by buyer and release. A repeated measurement of buyer demand together with the sellers' available slots could help test the assumed dependence. Aggregated filings cannot establish the existence or effect of the invented service contract.
