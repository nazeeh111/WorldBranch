# Follow-up design for boundary cases

This exploratory test follows the [fixed six-date sample](../docs/second-look.md). It is motivated by that sample's complete absence of action changes. The archive and original study outcomes have already been examined. The test is retrospective, with inputs and scoring choices recorded in version control before these additional model calls. It cannot establish prospective generalization.

## Selection

Use all 95 report dates from the study with adjacent outcomes. At each release, calculate mean gain for the full, older and half-strength networks using the actual 26 dated scenarios. Include every office where the three actions disagree. For each selected office in the published state order, match one office on the same date where these actions agree. Minimize the difference in absolute three-world mean gain per block slot. Break ties by postal code and do not reuse a control within a date. These are nearby controls to the extent possible. Check balance and report large residual mismatches. The full-precision selector uses only the prefix. The [frozen inputs](../results/boundary-cases.jsonl) contain 23 pairs on 20 dates. A release's paired outcome is never in its prompt. Historical publication dates and locations can overlap the earlier study.

## Calls and budgets

Use the original two roles, local Qwen3-0.6B weights, pinned MiroFish activation and interview code, OASIS post and explicit search, greedy single-thread llama.cpp configuration and seed 43. No real person participates. All arms receive the same state, advance, 26 whole-count baseline values, three shifts rounded to 0.1, weights, capacity, block size and prices. Include the reported Idaho zero. No retrieval or fresh contemporary information enters. Record the first direct count, an independent second count, the first count in a separate run of the same prompt and the second estimate exposed to a peer post. Check equality of first calls. Also collect one direct second estimate with neutral underscores to match peer input token counts. Each call is capped at 1,536 prompt bytes, eight decoded tokens and 1,800 seconds. Five calls per case, 230 completed receipts in total. A length control can itself affect behavior or convey digit counts. Report observed token and time differences. Model-related exposure is especially plausible in 2025. Split years in the output.

## Scoring

Parse the numerical evidence from each prompt. Form a 78-point empirical workload mixture by adding each shift to each local count with a floor at zero. For a model answer or average pair, translate the mixture so its median moves to that estimate and floor at zero. Evaluate the simulated record baseline by independent one-record movements at each of the 78 points. Use the local integer workload as the pool for outflows and at least the larger of that count and the ceiling of the adjustment for inflows. The expected change equals the specified shift up to the nonnegativity bound. Use a deterministic pseudorandom seed derived from 1701 and the prompt. Include the unshifted local empirical and exact shifted-mixture baselines. Numerical methods make zero language-model calls.

Use the same contract, Brier event, empirical coverage, absolute count error and conditional regret as the main study. Score all outputs against the next report for that exact reference week. Report action changes and whether they help, raw agreement, coverage and subgroup results. The original single direct call is the reference. Costs remain conditional. No interventions on real staffing are known.

## Allocate the second opinions

Every office receives a first opinion. Give only one office per matched pair a second opinion, for 69 calls. Compare targeting the sensitive office, targeting its stable match, fixed rotation in postal-code order (first on odd pairs, second on even pairs), smaller absolute margin per slot, and uniform random selection within the pair. Compute the random mean exactly. For scale also report first calls alone and all second calls. Repeat for direct, padded direct and communicating second opinions. The primary comparison is mean conditional regret of sensitive selection minus fixed and random allocation. Report direction and concentration without generalizing to the population. Use equal ceilings, and report actual charges for the selected subsets. Only the two fixed prompts represent additional model work. The experiment does not access private reasoning.

## Execution

Use the same source, binary and model paths as the [original local reconstruction](../docs/reproduce.md). Each numerical response is saved once and prompt-checked before reuse. Existing complete cells are verified on resume.

```sh
python3 -m research.margins external /path/to/llama-cli /path/to/weights.gguf scratch/boundary
```
