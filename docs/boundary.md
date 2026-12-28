# Do second opinions help where networks disagree?

**The extra direct and peer-informed estimates changed zero purchases.** An input-length control changed three. It helped in two offices and hurt in one. This is a negative result for a particular local model and interview protocol.

The [first experiment](second-look.md) had no action changes. We then fixed a [follow-up design](../research/boundary-design.md) and [46 prompt records](../results/boundary-cases.jsonl) in [commit 6cf7b20](https://github.com/nazeeh111/WorldBranch/commit/6cf7b20d197fc45550aef98bb1e38019bd5a5f4a) before running another 230 calls. Historical outcomes had already been examined. This follow-up is separate from the paper.

## Sample and controls

On each of the 95 scored dates, identify offices where full, older and half-strength networks do not agree about reserving. Pair each such office with a stable office on that date, using the closest available absolute expected saving per slot. This gave 23 pairs on 20 dates. The mean absolute within-pair gap was $0.57 per slot and the largest was $2.25 for Arkansas and Washington on February 13, 2025. Group means were $0.70 for sensitive offices and $1.15 for stable ones. This leaves substantial differences between the groups.

All methods see the same rounded evidence. The local baseline uses 26 counts. The equal mixture combines them with three possible shifts. The classical variant simulates 8,648,223 individual Bernoulli trials across the cases. Each language-model pair gets two calls to local Qwen3-0.6B. An independent first call is repeated for the shared-post arm. A fifth call pads the second direct prompt with underscores to match the shared prompt's input token count. The [MiroFish and OASIS adapter](reproduce.md#optional-fresh-model-calls) executes selected pinned components with explicit activation and a single searchable post. It omits the full social feed and cloud pipeline. All interviews are simulated.

## Scores

Smaller Brier scores mean better probability forecasts for the event that reserving costs strictly less. Error is the mean absolute count miss. Coverage is the share of outcomes inside the nominal 80% interval. Regret is mean excess cost under the assumed contract, relative to knowing the demand in advance.

| Method | Error | Brier | Coverage | Regret |
|---|---:|---:|---:|---:|
| State only | 35.64 | 0.18536 | 76.1% | $101.82 |
| Equal network mixture | 43.58 | 0.26142 | 71.7% | $150.64 |
| Individual record moves | 43.54 | 0.24515 | 73.9% | $150.64 |
| First estimate | 1,902.43 | 0.46915 | 13.0% | $223.78 |
| Direct pair | 2,923.40 | 0.46975 | 13.0% | $223.78 |
| Shared post | 1,902.43 | 0.46915 | 13.0% | $223.78 |
| Padded pair | 1,394.51 | 0.45104 | 15.2% | $240.69 |

Direct second answers matched the first 32 times, shared answers 46 times and padded ones 14 times. The largest direct error came from Idaho on October 1, 2026. A zero advance triggered the pre-existing local fallback. The two direct answers were 1,598 and 100,000. Their mean was 50,799 against a later count of 593. That one error accounts for 37.3% of total direct error. The padded answer was `000000`. Both extremes are retained.

| Group | Decisions | State-only error | Direct-pair error | Shared-post error |
|---|---:|---:|---:|---:|
| Sensitive | 23 | 33.46 | 3,852.59 | 1,911.43 |
| Stable | 23 | 37.83 | 1,994.22 | 1,893.43 |
| 2025 | 26 | 38.31 | 982.92 | 886.96 |
| 2026 | 20 | 32.18 | 5,446.03 | 3,222.55 |

The [score file](../results/boundary.json) includes five calibration bins, year splits, selection details and leave-one-date-out contrasts. Language-model training exposure is unknown, particularly for 2025. A later publication year does not establish a model's training cutoff.

## One extra call per pair

Giving every office one estimate and only one member of each pair a second uses 69 calls. Mean conditional regret follows. The random column in the raw results averages exactly over either recipient in each pair.

| Second-call recipient | Direct | Shared | Padded |
|---|---:|---:|---:|
| Network-sensitive office | $223.78 | $223.78 | $216.37 |
| Stable office | $223.78 | $223.78 | $248.10 |
| Smallest margin | $223.78 | $223.78 | $216.37 |
| Fixed rotation | $223.78 | $223.78 | $247.14 |
| Uniform random | $223.78 | $223.78 | $232.23 |

In the padded arm, targeting sensitivity saved $30.77 per case against fixed and $15.87 against random. Margin targeting tied it. Relative to the first estimate, the only action changes across all padded pairs were Connecticut on August 21, 2025 (+$1,118.79 regret), Mississippi on April 23, 2026 (−$296.74) and Idaho on July 2, 2026 (−$44.11). Padding can change behavior and disclose digit counts. These three switches give little support for a general targeting advantage.

The [receipts](../results/boundary-calls.jsonl) record 62,682 input tokens, 963 decoding steps and 21,894.857 summed wall seconds. The three full paired policies each use 92 calls. The shared and padded arms each have 25,102 input tokens, with 384 and 386 decoding steps respectively. The direct arm uses 24,910 and 385. Sensitive and fixed direct allocation use 18,597 and 18,704 input tokens respectively. Equal call ceilings leave differences in actual cost. The numerical baselines use zero language-model calls.

## Replay

```sh
python3 -m research.boundary_score results/boundary-calls.jsonl scratch/replayed
python3 -m unittest tests.test_boundary_controls
```

The scorer verifies each case against the evidence prefix and each recorded prompt against its expected digest, then regenerates [322 case-method rows](../results/boundary.csv). For a fresh run, use the pinned external files and command in the [design](../research/boundary-design.md). The same scorer accepts the directory of complete per-case receipts.
