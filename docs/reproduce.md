# Reproduce the release

Run from the checkout. The first-party code uses Python 3.11 or later, with the system IANA time-zone database. The reference run used CPython 3.14.7 on an Apple M4. Use 3.14 for exact floating-point serializations. The archive supplies 149 dated releases and the two commuting tables, so the core needs no internet access.

## Clean run

```sh
python3 -m unittest discover -v
node tests/casebook.mjs
node tests/market_ui.mjs
node tests/builder_edit.mjs
node tests/stockroom_ui.mjs output/casebook.html
node tests/session.mjs output/casebook.html check-downloads
python3 -m tests.downloads check-downloads
python3 -m tests.compatibility
python3 -m tests.update check-advance
python3 -m worldbranch report 2026-07-02 WA --reveal
python3 -m worldbranch replay 2026-07-02 WA -o branches.json
python3 -m research.rebuild check-run
```

Use new directories for the downloads and replay. Node 22 or later runs the optional interface tests. The first checks HTML fragments. The market tests exercise CSV previews, rejection of altered downloads and simulated interviews. The session test drives the studio event handlers with a small DOM test double. It sends requests to the real Python HTTP parser in memory, tests out-of-order responses and writes the same blobs as a user download. The CLI replays those downloads and verifies trace digests. These tests do not exercise a real browser or a listening socket. The last command regenerates forecasts, the release chain, experiments, article inputs and portable HTML. It reconciles the scored observations with the original milestones. It replays recorded model responses. Independent fresh generation is optional and described below. CPU and elapsed times vary. The release includes measurements for the recorded run.

The Washington forecast digest is `784f448f6c1523e0fe23218217611d4b16fe10910c1e9d164f103eab71a98a53`. Both paths have 26 workload rows with identical weeks and quantities. The mean saving from reserving is negative $135.02. The following report gives 5,671 claims.

## What to inspect

| Question | Inputs and outputs |
|---|---|
| What was actually published? | [Reconstruction recipe](data.md), [release table](../worldbranch/data/releases.csv), [observations](../worldbranch/data/claims.csv), [worker counts](../worldbranch/data/flows.csv) |
| Was the original scored? | [Forecast and outcome pairing](../results/chronology.csv), [Washington](../results/washington.md), [open cohort](../results/open-2026-12-23.jsonl) |
| Which model or compute policy helped? | [Protocol](../research/protocol.md), [study](../worldbranch/data/study.json), [paired rows](../results/forecasts.csv.gz), [allocation rows](../results/allocation.csv.gz), [CPU](../results/compute.json), [calibration diagnostics](coverage.md) |
| Which models saw a peer estimate? | [Simulated interview traces](../results/interviews.jsonl), [scores](../results/voice-scores.csv), [padding](../results/padding.jsonl), [matched inputs](../results/matched.csv), [one-call and concentration checks](../results/matched.json), [allocating second opinions](second-look.md) |
| How many comparisons can be certified? | [Screening](../results/screening.json), [sensitivity](../results/diagnostics.json), [four-cell changes](../results/rewiring.json), [simultaneous worker edits](network-limits.md), [service clearing](../results/pooling.json) |
| Do second opinions help near a switch? | [Follow-up](boundary.md), [frozen inputs](../results/boundary-cases.jsonl), [230 calls](../results/boundary-calls.jsonl), [322 scores](../results/boundary.csv) |
| Where do prices and evidence change a recommendation? | [Joint orders](council.md), [sequential sampling](measurement.md), [custom worlds](builder.md) |
| How accurate are the small quantum examples? | [Independent full-matrix and density-matrix checks](quantum.md#check-against-independent-calculations) |
| What survived independent challenge? | [First review](../reviews/methods.md), [responses](../reviews/methods-disposition.md), [manuscript review](../reviews/paper.md), [resolution](../reviews/paper-disposition.md), [replication and PDF checks](../reviews/accepted.md) |

## Optional fresh model calls

Weights, executable and simulator code are external to the distribution. Read their licenses. Neither external service credentials nor a platform login are required for this experiment. Use a new work directory and allow disk space for a local GGUF. On macOS the original binary came from [llama.cpp build b7200](https://github.com/ggml-org/llama.cpp/releases/tag/b7200). The model was a local [Qwen3-0.6B](https://huggingface.co/Qwen/Qwen3-0.6B) GGUF from Ollama, SHA-256 `7f4030143c1c477224c5434f8272c662a8b042079a0a584f0a27a1684fe2e1fa`. The runner checks the exact weight digest. Supply your own matching file. A different quantization is a different experiment.

```sh
git clone --no-checkout https://github.com/666ghj/MiroFish.git external/miro
git -C external/miro checkout 7657031ac01184afe2cb220f5ee3545573b5e843 -- backend/scripts/run_twitter_simulation.py
git clone --no-checkout https://github.com/camel-ai/oasis.git external/oasis
git -C external/oasis checkout e97a1d83761605a24a7dc91fa4d4e9defffa7e23 -- oasis
python3 -m research.voices external /path/to/llama-cli /path/to/weights.gguf scratch/answers
python3 -m research.evaluate scratch/numeric
python3 -m research.voice_results scratch/answers scratch/numeric/forecasts.csv scratch/scored
python3 -m research.matched scratch/padding --cli /path/to/llama-cli /path/to/weights.gguf
```

The main comparison calls the model 192 times. The additional sensitivity run generates 48 second answers against the **released** paired records, not a new first-round transcript. Use `--limit 1` on `research.voices` to run one cell. Each completed cell is saved separately. Verify the evidence, model and pinned components before reusing it. Each new call can take up to 1,800 seconds. There is no paid API, automatic fallback, retry or online retrieval. Exact generation depends on the CPU, runtime and weights.

The separate [boundary experiment](boundary.md) has its own frozen prompts, receipts and scoring code. To collect new answers after installing the same prerequisites, use `python3 -m research.margins external /path/to/llama-cli /path/to/weights.gguf scratch/boundary` and then `python3 -m research.boundary_score scratch/boundary scratch/score-boundary`. Existing complete cells are checked before they are reused.

The adapter hash-checks every imported source or SQL fragment. It loads the original activation method, IPC handler, OASIS step and interview methods, SQLite trace and explicit post/search operations. It supplies two roles, a fixed topology and schedule, a local model interface, and direct calls to the platform in place of a message queue. Feed updates are disabled. No platform-scale swarm, cloud entity extraction, automatic profile building, general social feed or report generation was run. The one post is visible only inside a disposable SQLite simulation.

## Package or host

```sh
python3 -m pip install .
worldbranch serve --port 8765
python3 -m tests.live
```

For a source install, pip resolves the build backend. The prebuilt wheel needs no additional Python dependencies. The runtime uses a local IANA time-zone database. On a clean checkout with uv 0.11.20 installed, the [bundled build backend](https://docs.astral.sh/uv/concepts/build-backend/) supports `uv build --offline --wheel --out-dir dist`. Install the local file with `python3 -m pip install --no-index --no-deps dist/worldbranch-0.1.0-py3-none-any.whl`. The live check opens a random loopback port temporarily. On hosts without loopback permissions, `tests/test_http.py` covers HTTP parsing and serialized responses in memory and the portable HTML opens without a port. The live API serves local files and recomputes decisions. Keep it on a trusted network. Use a private reverse proxy with access control and request limiting for any shared deployment. There is no server login or remote inference endpoint.

The [world builder](builder.md) also runs on arbitrary validated capacity networks directly in the offline file. To make a book with your own dates use `python3 -m worldbranch export my-book.html --case 2026-07-02 WA --case 2026-12-23 NH`. Choose publication dates, not reference Saturdays. Each book embeds all chosen variants and their historical settlements for offline use. Hiding an outcome in the interface is a presentation feature. For blind forecasting, use the streaming SDK with separated release inputs.

## Check the simulations

Run `python3 -m examples.stockroom` to see the [multi-day intervention](timeline.md) and its delayed-delivery control. Try `python3 -m worldbranch council --price 775 --summary` for the [five-office market](council.md) and `python3 -m worldbranch measurement 2026-12-23 NH --cost-cents 25 --summary` for a [stopping policy](measurement.md). With optional NumPy, `python3 -m research.spin_check --sweep` and `python3 -m research.noise_check` compare the quantum examples to independent matrix calculations. No hardware access or external calls are required.

## The decision graphic

The README uses a rasterized crop of Figure 1 in the verified paper. With Poppler installed, regenerate it in a new file using `pdftoppm -f 1 -l 1 -singlefile -scale-to 2100 -x 225 -y 1140 -W 1176 -H 438 -png output/pdf/claims.pdf decision`.

## Verify the custom handoff

```sh
python3 -m worldbranch export team.html --market examples/market.json --case 2025-02-06 NY
node tests/handoff.mjs team.html
```

The handoff test runs the embedded scripts without network access, sends the market to council, then restores the original claims case. See [replaying saved results](replay.md) to check individual downloads.

## Verify the package and historical index

The [release files](../output/) travel with the source. From a checkout run the following checks.

```sh
(cd output && shasum -a 256 -c SHA256SUMS)
python3 -m research.distribution output/worldbranch-0.1.0-py3-none-any.whl
```

For an offline install in a fresh environment use `python3 -m pip install --no-index --no-deps output/worldbranch-0.1.0-py3-none-any.whl`. The wheel carries the runtime, bundled data and studio. Experiments and paper sources are in the source archive.

From the release checkout run `python3 -m research.distribution dist/worldbranch-0.1.0-py3-none-any.whl`. This checks every file name, the embedded public resources, the console command and the SHA-256 record for every wheel member. To rebuild the historical disagreement index from the paired scores, use `python3 -m research.switches replay-switches.json` and compare with `worldbranch/data/switches.json`. The full reconstruction also checks this index.
