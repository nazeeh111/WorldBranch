**Independent review of packet `7c5200515798d439154127a6dea703f4a4d04b3bf8dd6e617f2699d99ca7ede6`**

The packet verified against the current files at intake. I recommend revision before submission. The main empirical findings survived independent reconstruction. The strongest missing result concerns what the communicating model actually did.

### Intended result and independent checks

The study forecasts the next report’s residence count for a completed week. It asks whether adding commuting flows to a local revision forecast improves a hypothetical capacity purchase. It separately studies sensitivity to network assumptions, allocation of computational effort, communication between simulated reviewers and a hypothetical service exchange.

I reconstructed the 149-release calendar, national totals, 4,845 resolved decisions and two unresolved origins from the packet. Full routing increased mean absolute error by 7.302 claims and changed 47 decisions, helping 20 and hurting 27. The mean regret difference was −$0.284 with a reproduced four-week block interval of −$2.163 to +$1.487. I found no future-outcome leakage in the reconstructed windows.

I independently reproduced all 12 rectangle reversals, the two measured-network disagreements, both sample-information examples, the 51 open forecast supports, all nine allocation policies, all four screening budgets, the 21 pooling reversals and all 288 rounded-input forecasts. The last check included 12,765,932 simulated individual moves. The fixed-margin proof and finite-mixture bounds hold within their stated scopes.

### Findings

1. **Major — The communication arm exactly reproduces one answer.** `manuscripts/claims.tex` lines 588–641 and `results/interviews.jsonl`. The second communicating response equals the first in **48 of 48** cases. Direct responses already agreed in 38. All ten changes eliminated a disagreement. Consequently, a single first call reproduces the communicating arm’s forecasts, scores and actions exactly, using 11,524 input tokens and 196 decode steps across 48 calls. Add this one-call comparison and report the agreement counts. This observation establishes output equality. The logs cannot establish why the model produced those answers.

2. **Moderate — The economic rankings in Table 6 hinge on two cases.** `results/matched.csv`. The entire $11.95 mean regret for each language-model arm comes from Maryland on November 5, a $573.43 error. The $8.02 for either adjustment method comes from DC on March 5, a $384.96 error. Communication improved absolute error on three cases, worsened it on seven and changed Brier loss on two. Report these counts alongside the means. In lines 636–640 clarify that the padded comparison combines 48 reused first calls with 48 newly recorded second calls. The recorded token totals agree.

3. **Moderate — The selected pooling failure obscures the aggregate result and its fragility.** Lines 685–692 and `results/pooling.json`. Under the same reference clearing rules, the 21 switches helped 14 offices and hurt seven. Conditional mean private regret fell from $31.84 to $30.63. New York was the largest loss. Massachusetts on June 12, 2025 contributed a $6,167.38 improvement, and omitting that release changes the mean difference from −$1.20 to +$0.07. Add the aggregate and influence check. These are unilateral comparisons with every other office waiting.

4. **Moderate — The sample-information calculation needs one explicit assumption.** Lines 471–487 and 728–734. The valuation uses the same expected saving within each network after every possible sample count. The binomial likelihood specifies the count distribution alone. State that conditional on the network, seeing the sample does not change expected contract saving. If sampling current filings also reveals workload within a network, the calculation requires conditional savings for each signal. Under the stated additional assumption I reproduced the Washington threshold of 38 and New Hampshire value of $13.51.

5. **Minor — Three numerical corrections.** Table 3’s 2025 local MAE is **56.92** from 56.9249965. The lower-exposure local volume-normalized error on line 419 is **1.03%** from 1.0252024%. Table 7’s older New Hampshire shift is **59.77** from 59.7675654. Regenerate the displayed figures at the final precision from the saved statistics and flows.

6. **Moderate for blind submission — The public links identify the repository owner.** Lines 25–26, 770 and 876–878 embed `nazeeh111`. If anonymity includes linked material, provide an anonymous supplement and verify the exported PDF’s link destinations.

The manuscript appropriately calls its intervals descriptive. A sensitivity check with 13-week blocks gave a Brier difference interval of −0.000166 to +0.004349 using only eight blocks. The four-week result should carry no claim of robust statistical significance. Removing any one of four releases separately reverses the sign of the mean regret difference.

### Sources read

- `reviews/manuscript-criteria.md`, `manuscripts/{claims,figures}.tex`, `docs/data.md`, `research/protocol.md`
- `research/{evaluate,matched,miro,rewire,screen,voice_results,voices}.py`
- `worldbranch/{archive,budget,decision,engine,geo,ledger,pool,probe,rewire,world}.py`
- `worldbranch/data/{claims,flows,releases,states}.csv`, `worldbranch/data/study.json`
- `results/{chronology,matched,voice-scores}.csv`, `results/{compute,diagnostics,matched,pooling,rewiring,screen-compute,screening,voice-study}.json`, `results/{interviews,padding,open-2026-12-23}.jsonl`

I used the frozen snapshots and in-memory calculations only. Source PDFs, external timestamps, hardware identity and third-party inference execution were outside this review. No files were edited.
