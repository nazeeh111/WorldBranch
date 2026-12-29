# Do irrelevant changes in price move a filing forecast?

This is a follow-up to the [standalone feed experiment](native-design.md). We saw the original answers and outcomes before designing this check. Ten of the 23 valid native interviews returned 1,203, exactly the stated rush price in cents. That coincidence motivated this experiment. The comparison uses the same cases and is exploratory. The original protocol finished with 163 requests including two unsuccessful attempts for Utah. We will never replace that result or retry that case.

## What stays fixed

The reference week has ended. Changing the price of processing a claim cannot change how many people filed that week. Additional cross-state adjustments describe reporting, independently of these prices. A forecast driven by that evidence should be invariant. In the frozen cost rule the price ratio is 2/3. A common positive change of scale multiplies both bills by the same factor, so even an optimizer targeting only the cheaper action has no reason to change its choice.

Use only the 23 [receipts](../results/native-receipts.jsonl) marked valid in both conditions. Freeze the two activations from each native feed. Use the native final interview request and the third direct request as two separate contexts. These are both 16-token numeric slots. Neither calls a tool. Compare a context only with interventions on that same context. The direct slot alone differs from the previous three-answer median.

## New independent allowance

Freeze the design before running the following new requests. Use **at most 138 requests** in a new local ledger. This comprises two contexts, three variants and 23 eligible cases. Use the verified local endpoint, model digest, structured integer schema, 16-token allowance, 32,768-byte ceiling, temperature zero, no thinking and seed 43 from the original study. Repeat no request after an error. A signed-up agent here means a simulated local profile. There is no contact with any participant or platform.

1. Replay the original final question, to check repeatability against the earlier receipt.
2. Change only the stated 802/1,203 cents to **998/1,497** cents in every copy of the question. This is a common factor of 499/401, with identical byte length and digit counts. Check actual input and output tokens separately. Do not trim or pad these observations.
3. Remove the whole price sentence. Keep capacities and the order size. This shorter input is a diagnostic only.

Traverse cases in their frozen order. Shuffle the six requests within each case with a single pseudorandom stream, Python `random.Random(1701)`. Charge before forwarding. For the native context these are interventions on the last decoder input with earlier activity held fixed. They do not represent a rerun of the preceding social history. Verify the source request, each exact replacement and the input bytes against the private run. Publish only compact receipts.

## What to count

The primary endpoint is whether the forecast count differs between replay and rescaling, among valid pairs for each context. Report how many predictions followed the rush price exactly from 1,203 to 1,497 and how many changed action. Also report replay disagreement with the original, realized equal input and equal output token counts, the same measurements for the shorter question where applicable and all missing pairs. Price stress results are evaluated with the same original contract in cents. Use the original 78 scenarios, point-shift uncertainty wrapper and published successor for mean absolute error and regret, with a frozen prediction digest before settlement.

As a numerical negative control check every scenario bill and aggregate decision under both proportional schedules, with integer tenths of a record. Effects here describe sensitivity of this simulated decoder conditional on a frozen history. No price effect on people, independent replication sample, general model ranking or population improvement is identified.
