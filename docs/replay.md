# Replay a result without a server

The SDK can recalculate a studio download and compare every saved field, including every branch and trade. Keep the original file. The command reads it and prints a short check result.

```sh
python3 -m worldbranch verify market-run.json
python3 -m worldbranch verify spin-network.json
python3 -m worldbranch verify stockroom.json
```

These examples use full downloads from **World builder**, **Quantum network** and **Stockroom**. The same command accepts complete downloads from the council, measurement planner, service pool, paired-error lab and Bell trials. For the council, a built-in offer uses the bundled example. A custom offer includes its own world.

## Claims forecasts and branches

To check a file without opening the outcome, provide a forecast lock. To verify a branch trace, provide the exact corresponding lock as well. A lock for another network or another day will fail.

```sh
python3 -m worldbranch issue 2026-07-02T12:30:00Z WA -o original.json
python3 -m worldbranch verify original.json
python3 -m worldbranch frozen original.json -o branches.json
python3 -m worldbranch verify branches.json --original original.json
```

For later local releases pass `--data` with the [updated archive](data.md#add-one-release). The verifier rebuilds the forecast from the release timestamp, office and world, then checks the saved snapshot. The separate `frozen` command runs directly from the snapshot. Neither command ingests an outcome.

## Read the result

A successful result has `matches` set to true, the type of calculation and a digest of the recomputed result. A mismatch gives a nonzero exit status and a field name or shape error. The [reader](../worldbranch/verification.py) rejects repeated JSON keys, non-finite numbers and inputs over 8 MiB. The comparison treats the JSON numbers 1 and 1.0 as equivalent and distinguishes booleans. Floating-point differences across runtimes may fail exact replay. The reference build uses CPython 3.14.7.

### Check the lab downloads across interpreters

Run `python3 -m tests.compatibility` from the checkout with each interpreter. It compares the stored data with the download bytes and recomputes all 19 Bell, spin, paired-error and stockroom records. The command prints one digest covering all 19 results. The quantum kernels explicitly order the real and imaginary products and normalize signed zero in stored amplitudes. This protects trace identities against differences in native complex multiplication. Platform math libraries can still differ. On the reference Mac, CPython 3.12.16, 3.13.2 and 3.14.7 all returned `4197d2fe6406c9d8c49fe39fa682bd13dce13819649aeb9e0b79f4046e2d6340` for the shipped casebook.

A matching run demonstrates consistency with the supplied inputs and this version of the SDK. An edited title or evidence note can leave a market's calculations unchanged. An input and its outputs could also have been changed together. Check sources, publication times and independently recorded files separately.

Use a full studio download. A summary, an input-only world, a sensitivity table or a Markdown report lacks the required replay data. Use `worldbranch audit` for an existing settlement database and `worldbranch resolve` for the timestamped JSONL cohort.
