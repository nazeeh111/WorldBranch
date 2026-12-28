# Local models and Codex

The studio is read-only. Only the separate `advise` command or your own SDK program can call a provider. A provider estimate is uncalibrated, is returned separately and cannot replace an original in the ledger.

## Codex

From a trusted checkout, register the [stdio entry point](../integrations/codex.py) in the Codex CLI.

```sh
codex mcp add worldbranch -- python3 "$PWD/integrations/codex.py"
codex mcp get worldbranch --json
```

You can also start the server with `python3 -m worldbranch.mcp` from the checkout. See the [Codex MCP documentation](https://developers.openai.com/codex/mcp/) and the [MCP tools specification](https://modelcontextprotocol.io/specification/2025-11-25/server/tools) for client setup. All thirteen tools run locally against bundled data or inline inputs. They accept no file paths or provider options, make no network requests and leave the original forecasts unchanged.

### Investigate a decision before revealing its outcome

Try this request in a connected client.

> Find the Washington disagreement with older flows in 2026 using wb_switches. Keep outcomes hidden. Use the case day as as_of for wb_forecast, wb_compare and wb_bands. Save the forecast ID. Explain what measurement would change the order and how the intervals differ. Stop before scoring.

| Tool | Example arguments | What to read |
|---|---|---|
| `wb_switches` | `{"comparator":"older","state":"WA","year":"2026"}` | The historical index selects disagreements at the published contract. Positive gains favor reserving. |
| `wb_forecast` | `{"as_of":"2026-07-02","state":"WA"}` | Save `id`, the issue-time `origin` and `forecast.action`. A date means the end of that Eastern day. Supply a UTC offset for a precise cutoff. |
| `wb_compare` | Same arguments as the forecast | Compare the alternatives, paired cost differences and `comparison.observation`. The costs are conditional on the routing assumptions. |
| `wb_bands` | `{"as_of":"2026-07-02","state":"WA"}` | Compare the network and local count intervals against their raw ranges. Each correction uses earlier errors available by the cutoff. It carries no coverage guarantee. |
| `wb_score` | Original forecast arguments plus `forecast_id` set to the saved `id` | Explicitly request the next report. A mismatched ID fails and an unavailable outcome stays open. |

The switch comparators are `local` (default), `older`, `half` and `shuffle`. Omit the state or year to widen the search. The default page has ten cases. Set `limit` from 1 through 20 and pass `next_offset` back as `offset` with the same filters until it is null. The counts cover the full selection. Only an explicit JSON boolean `"reveal":true` adds outcomes and a review of the full selection to that call.

### Test assumptions

* **Routing.** Call `wb_stress` with `{"as_of":"2026-07-02","state":"ID"}`. Holding workplace and residence totals fixed, the order first reverses at level 733, a 7.33% relative limit on each route. Repeat with `"ceiling":732` to see the bound below that switch. Each level is one ten-thousandth of the chosen scale. The default ceiling is 1,000 for `relative` and 10,000 for `survey`. You can edit contract terms in `world` while keeping the full 2016–20 flows. The result summarizes the edits. Use the SDK or CLI for the worker table.
* **Capacity exchange.** Call `wb_market` with `{"budget":312}` for the New York example. The buyer waits when linked and reserves in isolation. The `cuts` entries identify which routes reverse that choice when removed. Market costs are in **cents**. Forecast and stress gains are in **dollars**. These results describe the simulated trades only.
* **Custom markets.** Pass a complete [market object](builder.md) in `spec`. The tool schema includes an editable two-desk example. Each scenario costs four evaluations plus two per route. The default and maximum `budget` are 8,000 evaluations. An insufficient budget fails before the first evaluation. The response includes `calls`, `checkpoint` and `trace_id` and omits individual branch logs.
* **Circuit simulations.** Use `wb_noise` with marginal rates `first` and `second`, joint rate `joint` and `fee` for the [correlated-noise example](dependence.md). Use `wb_bell` for the separate phase-correction demonstration, capped at 1,024 matched trials.

### Investigate a switching point

| Tool | Arguments | Interpretation |
|---|---|---|
| `wb_measurement` | `{"as_of":"2026-12-23","state":"NH","cost_cents":25,"seen":1}` | The best route and fixed alternative, plus a [stopping rule](measurement.md) after one hypothetical record. Supply no individual data. |
| `wb_council` | `{"price_cents":775,"profile":"10000","budget":1664}` | [Joint orders](council.md) in input order. One means reserve. Compare the same offices with and without trade. The default profile has everyone waiting. Pass an inline `spec` like `wb_market` for up to eight offices. The budget covers two networks times all combinations times all scenarios, at most 40,960. |
| `wb_stockroom` | `{"limit":3,"delay_percent":80,"day":3}` | [Multi-day inventory](timeline.md). Compare expected cost across 192 possible continuations with the illustrative day-three events. `calls` counts trace steps only. |
| `wb_spins` | `{"sites":3,"graph":"ring","coupling":2,"field":2,"time":5,"steps":32}` | [CPU spin simulation](quantum.md). Check `convergence.gain_interval` before trusting the sign of the displayed gain. |

### Check the session

Send one UTF-8 JSON-RPC request per line, up to 32 KiB including the newline. Each process allows 128 tool attempts, including failed calls. Read `_meta["worldbranch/callsRemaining"]` on a tool result. Listing tools and pinging the server are free. Start a new process after the allowance runs out.

After initialization, put all tool inputs under `params.arguments`. This request spends one session call and allows exactly 312 market evaluations.

```json
{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"wb_market","arguments":{"budget":312}}}
```

Check `isError` first. Successful calls return JSON text in `content[0].text`. Clients negotiating `2025-06-18` or `2025-11-25` also receive the same object in `structuredContent`. Run `python3 -m unittest tests.test_providers -v` to exercise the stdio entry point, outcome controls and budgets against the local evidence.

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
