# What does a second opinion buy?

On the 48 simulated interview cases, no allocation of the recorded second calls changed a purchase. A single Maryland miss accounted for all $11.95 mean conditional regret. This is a follow-up to the [paper](../output/pdf/claims.pdf), evaluated on the same six dates. It reuses the [recorded responses](../results/interviews.jsonl). No fresh model calls were made for this replay.

| Allocation of independent second calls | Calls | Input tokens | Decoding steps | Count MAE | Brier | Regret |
|---|---:|---:|---:|---:|---:|---:|
| First response only | 48 | 11,524 | 196 | 81.354 | .009585 | $11.95 |
| Interaction sensitivity | 60 | 14,447 | 246 | 82.406 | .009307 | $11.95 |
| Small normalized margin | 60 | 14,444 | 246 | 82.167 | .009338 | $11.95 |
| Fixed rotation | 60 | 14,447 | 246 | 80.219 | .009585 | $11.95 |
| Random mean | 60 | 14,417 | 245 | 81.122 | .009515 | $11.95 |
| All second calls | 96 | 23,096 | 392 | 80.427 | .009307 | $11.95 |

Give every office a first call, then select two offices per date for a second opinion. Use the pair's mean count when selected. At each date the selector evaluates three networks on all 26 prior weeks for all eight offices, 624 numerical gain evaluations. These are available to every selector. The interaction rule orders offices by the value of knowing the network and breaks ties by the range of gains divided by the absolute mean gain plus one cent. The margin rule selects the smallest absolute mean gain per block slot. The rotating pair moves two positions each date in the study's fixed listing. The comparison uses full numerical support to allocate model calls. The paper separately allocates numerical evaluations from a small pilot.

The direct interaction and rotation policies used equal call, input-token and decoding totals. Interaction selection improved the Brier score relative to rotation and worsened mean absolute count error (MAE). With a shared peer post the second response matched the first across all 48 cases. In that arm every assignment reproduces the single-call result. The length-matched direct control gives the same action result.

## Exact random comparison

Choosing two of eight offices gives 28 pairs per date. Over six dates there are 481,890,304 possible schedules. The [replay](../research/second_look.py) counts all of them by combining date-level distributions. The [independent check](../tests/test_second_look.py) splits the schedule in half and counts compatible triples by binary search. Among the 10,762,263 direct schedules matching the interaction policy's exact input and decoding totals, 90.38% had lower MAE, 0.66% tied and average MAE was 81.162. The [results](../results/second-look.json) include every selection, all controls, the distribution and recorded call times.

Conditioning on realized generation length is retrospective. It uses information unavailable to a scheduler in advance. The fractions describe this sample and these recorded responses. They do not test general superiority or expose hidden model reasoning. The model family could have encountered related records during training.

```sh
python3 -m research.second_look second-look.json
cmp second-look.json results/second-look.json
python3 -m unittest tests.test_second_look
```
