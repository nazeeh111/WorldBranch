# Reproduce the two-agent feed experiment

The [24 frozen office-weeks](../../results/native-cases.jsonl) and [study design](../native-design.md) were fixed at [2ffad1f](https://github.com/nazeeh111/WorldBranch/commit/2ffad1f4b235e7a4e9c0d26726072b9d80dbf98e). This optional research runner uses an unchanged MiroFish Reddit script, a local model and private, disposable simulated accounts. The main studio and SDK require none of these dependencies. No requests reach a social network.

## What happens in each case

1. Create a private database. Seed one post with the dated question and a short state and month/day label, such as `WB-TN-0108`. Two simulated profiles activate in successive rounds. Each can choose from 13 native tools. Ask the second agent the original question through the [runner's interview queue](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/scripts/run_reddit_simulation.py#L214-L246).
2. Independently ask the same question with each of three [fixed role prompts](../native_cases.py) and no social context. The direct estimate is the median. A missing or incomplete numeric reply is a failure. Preserve the first reply as a cheaper comparator.
3. Check whether the first agent liked the original post, increasing its visible score from zero to one. Require both refreshes in order, a unique seed post, the precise refreshed post in the final interview, matching native agent log and model request, and agreement between SQLite and the command response. If the vote is verified, copy the final model request and change **one byte**, the displayed score from 1 to 0. Keep history, including the second agent's own action, fixed. Count the two reused activations and one new model call. If ambiguous, mark the control unavailable.

The quantitative briefing is shared. The feed carries the label, simulated timestamps, personas, messages and tool history. The direct prompts omit that context. A forecast difference could reflect any of these inputs.

The signal comparison measures sensitivity of one simulated response to one displayed number. It does not simulate an entire history with the first agent absent. Profiles and their required demographic fields are fictional. This standalone workflow excludes the hosted graph, automatic profiles, Twitter and report generation. The [original two-call comparison](../../docs/reproduce.md#optional-fresh-model-calls) uses a separate protocol.

## Local prerequisites

The collection harness was designed for macOS on Apple Silicon with `/usr/bin/sandbox-exec`, CPython 3.11.15 for the upstream stack and uv 0.11.20. From the WorldBranch checkout run the controller with Python 3.11 or newer. Use a private work directory. Never point a run at an existing social database. MiroFish [deletes an existing database](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/scripts/run_reddit_simulation.py#L571-L580) in the simulation directory at startup.

Obtain the [pinned MiroFish source](https://github.com/666ghj/MiroFish/tree/7657031ac01184afe2cb220f5ee3545573b5e843) and [o200k_base table](https://openaipublic.blob.core.windows.net/encodings/o200k_base.tiktoken). Setup validates the runner, upstream lock, derived PyPI wheel hashes and tokenizer table before staging. No third-party runtime source, tokenizer or model weights are bundled here. Review the source and licenses before running. Replace the paths in the first four assignments.

```sh
umask 077
src=/path/to/MiroFish
table=/path/to/o200k_base.tiktoken
py311=/path/to/python3.11
d="$PWD/.work/replication"
mkdir -p "$d"
python3 -B -m research.native_runner.prepare "$src" "$table" "$d/runtime"
uv venv --python "$py311" "$d/runtime/env"
uv pip install --python "$d/runtime/env/bin/python" --default-index https://pypi.org/simple \
  --only-binary :all: --no-deps --require-hashes -r "$d/runtime/wheels.txt"
python3 -B -m research.native_runner "$d/runtime" "$d/results"
python3 -B -m unittest -v research.native_runner.test_runner
```

The 90 runtime wheels derive from the [upstream lock](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/uv.lock). This selection omits four declared packages unused on the Reddit path, pre-commit, pytest, pytest-asyncio and unstructured, plus their unneeded dependencies. A full dependency check can flag those four omissions. Never use this environment as a general MiroFish installation. The preflight checks [33 pinned source files](upstream.json) from [OASIS 0.2.5](https://github.com/camel-ai/oasis/tree/e97a1d83761605a24a7dc91fa4d4e9defffa7e23) and [CAMEL 0.2.78](https://github.com/camel-ai/camel/tree/9a64b19e1eab529173da5f18c230064c564aeb5c). These commands do not invoke a model.

## Collect fresh responses

Use an existing local-only Ollama 0.40.22 at 127.0.0.1 port 11434 with cloud features disabled. The expected `qwen3:0.6b` model digest is `6f76d4346c34ba89df6e137fb661b4bb4daf322c1151b6ef0dfda981070a851f`. The harness checks the model and version and never pulls weights. The simulation process inherits no API credentials and can only connect to a loopback relay for its case. It writes only inside that case. The relay limits each arm to three [chat requests](https://docs.ollama.com/api/openai-compatibility), plus the optional vote control. The 32,768-byte per-request ceiling applies to the complete inference body after serialization. Calls receive up to 128, 128 and 16 output tokens, respectively. The extra control uses 16. The relay sets temperature zero, seed 43, thinking off, and a nonnegative integer schema for forecasts. Social actions retain their original tool interface.

```sh
python3 -B -m research.native_runner "$d/runtime" "$d/results" --run --limit 1
python3 -B -m research.native_runner.verify "$d/results"
python3 -B -m research.native_runner "$d/runtime" "$d/results" --run
python3 -B -m research.native_runner.verify "$d/results"
```

The first invocation stops after one case. A repeat validates existing complete cases, then continues with the next one. Each model request is charged before forwarding. There are at most 168 new requests. A refused extra model call fails that case. Missing usage stays unknown. A failed runtime or unverifiable spending limit stops collection. An interrupted case with unmatched charges cannot be automatically retried. Inspect its private files and preserve its ledger.

## Read the records

`receipts.jsonl` contains the compact per-case records. `native` contains two actions followed by the interview, `direct` contains the three numeric requests, and `control` holds only the extra intervention request when available. `reused` counts the two prior activations. The `checks` fields cover the process exit, database, request, vote and one-byte evidence. `calls` counts new requests. Model seconds record local endpoint wall time. Runner seconds include startup and shutdown. Runner CPU seconds cover the simulation child process, excluding the separate inference server. The compact file omits copies of the public questions. Prompt content, tool arguments, logs, native IDs, databases and transcripts stay in the private output directory. Share only reviewed aggregate records.

A fixed seed cannot guarantee identical generations. Native feed timestamps and tool identifiers can change even when every substantive input agrees. Check the published receipts separately from a fresh run. Historical exposure of cases or related reports during model training remains possible.
