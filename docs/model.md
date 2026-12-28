# How a decision is made

An office imagines following up on one record per resident filing. It already has regular capacity and must decide whether to book one extra block before the residence count arrives. The next report covers an already completed week. No staffing scenario is allowed to change how many filings occurred.

## Evidence at one origin

The publication clock starts at the printed Eastern embargo. In [the archive reader](../worldbranch/archive.py) the next week's report resolves only the preceding Saturday. A missing report leaves an open original. No feature uses a later residence count. The online study judges all registered methods first and only then updates the rolling history. Replays are retrospective. The [December locks](../results/open-2026-12-23.jsonl) have separate registration and effective evidence timestamps.

Each shock index selects one complete historical revision week for every state and branch. Multiply today's advance by that historical ratio of residence to advance. Clip a ratio to the range 0.5 to 1.5, using one for a historical zero. A current zero uses the actual historical residence vector for that office. Preserve the printed zero. The 26 scenarios represent empirical spread. These coarse probabilities do not guarantee coverage.

For each workplace, take the positive excess over its own eight-pair median advance rescaled to the current national panel size. The scaling calculation replaces any current zero with that state's median. Cap excess by the smallest local scenario. Reassign only this excess toward homes using workplace shares. The unchanged part absorbs all disabled routes. Every movement has exactly one sender and receiver. The assignment conserves the local scenarios' total in each shock. It cannot by itself correct a national revision bias.

A staffing decision minimizes mean dollar cost. Waiting pays for overflow at the rush rate. Reserving pays for every extra slot plus remaining rush demand. The decision event used for the Brier score is the least integer workload making the block strictly cheaper, including all larger counts. The forecast probability of that event is distinct from the average saving. Costs vary with the size of a miss.

## Challenge an answer

- **Change vintage.** Compare two measured worker networks. Half strength is a stress assumption, motivated by possible attenuation of the commuting proxy. It is not an estimated remote-work effect.
- **Remove routes.** For arbitrary weakening of any active edge, the focal net change lies between the negative outflow and the positive inflow. Both endpoints are attainable by setting individual retention rates to zero or one. Expected savings increase weakly in the net change. Removing the largest helpful links first finds the fewest deletions that can reverse a single office's action.
- **Keep every worker total.** `python3 -m worldbranch rewire 2026-07-02 ID` finds a single four-cell exchange with the smallest worst relative edit. Both margins, all within-state counts and every nonzero corridor remain fixed. [Replay the changed cells](../results/idaho.md). No guarantee covers multiple simultaneous exchanges.
- **Test a measurement.** `python3 -m worldbranch probe 2026-12-23 NH --records 100` compares the largest predicted route difference between two networks. It computes sample value before collection cost under an explicit prior and hypothetical independent sampling from identifiable excess filings. A linked administrative panel and a credible baseline would be needed. Individual claims data are never supplied.
- **Compare numerical work.** `python3 -m worldbranch integrate 2026-07-02 --budget 738` returns action bounds for an equal mixture of the two ACS networks and the half-strength network. It counts detailed payoff evaluations after saturation checks. The interval controls error relative to this finite mixture. It provides no guarantee about an actual office.
- **Trade while holding demand fixed.** `python3 -m worldbranch pool 2025-02-06 NY` models bilateral purchases of spare regular capacity. Each route's cap is the lender's regular capacity times its commuting share to the borrower. Higher shares clear first, with postal codes breaking ties. Offices act as price takers. Lenders earn $10.02 per slot and spend $8.02 in handling. Borrowers avoid a $12.03 rush charge. Nobody can lend a purchased block. Internal payments cancel in the system sum. This is a hypothetical contract, with no evidence of actual cross-state service eligibility.

## Beyond this decision

Use `Checkpoint.freeze` with a JSON mapping and `fork` with named actions. The kernel receives a fresh copy for every action and trial. Call `tape.uniform("weather", day)` for a draw keyed by event, not by branch or call order. Branches can consume different numbers of events without moving the other draws. Keep kernels deterministic, avoid ambient clocks and files, and name different events differently. The call budget is checked in advance. It does not contain side effects inside a user-written kernel.

The [warehouse](../examples/warehouse.py) illustrates changing a stock over several days. The [circuit experiment](../examples/circuit.py) evolves complex amplitudes. In the Bell experiment, the success probability is one half times one plus the residual phase cosine attenuated by a Gaussian drift and the probability of a phase flip. The interface compares that analytic integral with matched simulated measurements. This small demonstration has no empirical hardware calibration or quantum speedup claim.
