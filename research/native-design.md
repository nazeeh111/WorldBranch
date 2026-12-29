# Standalone feed study plan

This extension is retrospective. The historical outcomes and earlier experiments are public. The cases, prompts, contrasts and scoring rules below are fixed before making the new model requests. The newer runner uses a separate budget and a different inference engine from the [earlier comparison](protocol.md).

## Cases

Use the first release in each calendar month of 2026. Exclude every office-week from the [earlier interviews](../results/interviews.jsonl) and [paired follow-up](../results/boundary-cases.jsonl). For each release, form two groups by the Census fraction of workers whose state of residence differs from the workplace state. The high group exceeds 5%. Within each group pick the smallest absolute expected gain per block slot, breaking ties by postal code. Use the 26 rounded local counts and three rounded additive shifts in the displayed evidence. Clip negative loads to zero. Each of the 78 combinations gets equal weight.

This produces [24 prompts](../results/native-cases.jsonl), SHA-256 `0c73ac3f33aa8763bfb98ae632f29ac87f244bedb9b01cc93b2a3aacbf586f7a`. [The selector](native_cases.py) reads no outcomes to choose offices. These office-week prompts are new to the model comparison. This is an enriched sample of close decisions. It cannot estimate how common close decisions are. The model could have encountered the events during training.

## Equal allowances

Use locally installed Qwen3 0.6B through a private Ollama endpoint with cloud features disabled, seed 43, temperature zero, thinking disabled. No tools for web retrieval or contact with actual social accounts. Cap every request at 32,768 UTF-8 body bytes. Cap generated tokens at 128, 128 and 16, respectively. Each condition has at most three requests. Collect realized bytes, input and output tokens, elapsed model time and available process time. A ceiling does not imply identical realized consumption. A structured integer response is required for numeric calls. No retries of a model call.

- **Native feed.** Run the unmodified [MiroFish Reddit simulation script](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/scripts/run_reddit_simulation.py) with two simulated profiles, one private database per question and the public question as the initial post. Activate one agent per round, then interview the second agent through its native command queue. Use the final integer. Check database events and request evidence of interaction. This examines the standalone runner with prepared profiles. It bypasses cloud graph extraction, automatic profiling and report generation.
- **Direct.** Ask three independent numeric questions, each with the identical dated prompt and one fixed role from `PROFILES`. Use their median. Record the first direct answer as a cheaper reference.
- **Signal check.** When the first agent's positive vote is verifiably present as a score of one on the seeded post in the final interview, spend one additional 16-token request. Keep the final request fixed except for changing that displayed score to zero. Count the two reused activations. Record missing or unprovable comparisons as unavailable. This controlled change tests the simulated response to a displayed vote, conditional on a fixed history. The agents may also have acted in other ways. It cannot identify effects on people.

At most 168 new calls in total. A failed or missing forecast is reported separately. Score valid paired cases together, state the denominator and do not impute missing answers. Preserve the preliminary Kansas plumbing trials separately. Those trials informed the choice to request integers after two truncated interviews.

## Evaluation

Before reading the next report, freeze the predictions for a date. Score each case against the subsequent report only when the published reference week advanced by exactly seven days. Use the first count by residence. Never write to the prospective cohort. Apply the baseline illustrative 802-cent reservation and 1,203-cent rush contract to that one realized count under both choices. The action does not change filings.

Use the [existing uncertainty wrapper](../worldbranch/providers.py). Translate the 78 loads to the model point by shifting their median and floor at zero. Compare with the rounded local empirical distribution, the unshifted 78-load mixture and the [record-movement agent model](boundary_score.py), seeded from the question exactly as before. Charge the numerical comparators their actual operations and zero model calls.

The primary comparison is mean conditional regret, native minus direct. Report action changes, ties and which changes helped, count MAE, 80% interval coverage, Brier score, a five-bin calibration table and both subgroup results. Use a leave-one-date-out range to check concentration. Also report vote delivery, changes in point or action when the vote is hidden and any changed-input token counts. Forecast differences alone cannot separate social interaction from framing, context length and decoding. Draw no population or platform ranking from this small study.
