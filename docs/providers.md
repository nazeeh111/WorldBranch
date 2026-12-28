# Local models and Codex

The studio is read-only. Only the separate `advise` command or your own SDK program can call a provider. A provider estimate is uncalibrated, is returned separately and cannot replace an original in the ledger.

## Codex

From a trusted checkout, register the [stdio entry point](../integrations/codex.py) in the Codex CLI.

```sh
codex mcp add worldbranch -- python3 "$PWD/integrations/codex.py"
codex mcp get worldbranch --json
```

Or run `python3 -m worldbranch.mcp` as a local MCP server from the checkout. [Codex MCP documentation](https://developers.openai.com/codex/mcp/) and the [MCP tools specification](https://modelcontextprotocol.io/specification/2025-11-25/server/tools) describe the client and protocol. The entry point handles one JSON-RPC message per line. It offers five read-only tools. Files, model credentials and network requests are outside the tool interface. Start a new process after the 128-call allowance is exhausted. The browser and CLI remain independent.

Try this request in a client with the server enabled.

> Use wb_forecast for WA as of 2026-07-02. Save the ID. Use wb_compare with the same inputs to compare routing assumptions. Show me the measurement that matters before looking up the outcome. Only after that, use wb_score with the saved forecast_id.

Use `wb_noise` with the two marginal rates `first` and `second`, joint rate `joint` and `fee` for the [correlated-noise example](dependence.md). Use `wb_bell` for the separate phase-correction demonstration. It has a cap of 1,024 matched trials. The full API supports more trials. Run `python3 -m unittest tests.test_providers -v` to exercise the protocol with real local evidence and a subprocess, including a mismatched lock.

## Provider adapters

For a Qwen3 GGUF and a trusted llama.cpp CLI, give the paths to files you already control. The adapter targets the b7200 command interface.

```sh
python3 -m worldbranch advise 2026-07-02 WA --provider llama --binary /path/to/llama-cli --model /path/to/qwen3.gguf
python3 -m worldbranch advise 2026-07-02 WA --provider ollama --model qwen3:0.6b
```

Ollama must already be running with a locally installed model at 127.0.0.1 port 11434. The adapter uses [generate](https://docs.ollama.com/api/generate). It never pulls weights. Keep the local server configured for local inference. Verify its own data handling. The test run here used the llama.cpp binary. An active Ollama daemon was not verified.

```python
from worldbranch import as_of, issue
from worldbranch.providers import Budget, Session, QwenGGUF

lock = issue(as_of("2026-07-02"), "WA")
provider = QwenGGUF("/path/to/llama-cli", "/path/to/qwen3.gguf")
session = Session(provider, Budget(calls=1, prompt_bytes=1536, output_tokens=8))
comparison = session.request(lock)
```

The byte cap covers the evidence prompt. Chat framing is separate. The decode cap is passed to the runtime. Timeouts are per attempt, not an invoice or hard CPU quota. Trusted custom providers implement `estimate(prompt, budget)` returning a nonnegative count and a usage dictionary, with their own timeout and output enforcement. Failed calls count. The prompt excludes the later settlement. The distribution around an alternative point estimate reuses the empirical local spread. This assumes transportable residuals and needs separate calibration.

For the controlled experiment, use [the fixed design](../research/protocol.md) and [the restricted comparison runner](../research/voices.py). It uses two scheduled simulated reviewers and an explicit post. It is a component-level comparison, not a benchmark of the full default MiroFish product.
