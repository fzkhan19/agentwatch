# AgentWatch reports

`python -m agentwatch.reports.html --runs <dir> [<dir> ...] --out <file.html>`
(`agentwatch/reports/html.py`, standard library only) builds one self-contained
HTML file (inline CSS, no JavaScript, no external URLs) from one or more batch
output directories. Each run directory must contain `results.jsonl` and
`run_meta.json` as written by `agentwatch.batch.write_outputs`.

## Metrics (computed exactly as in `reports/html.py` `_group_metrics`)

Rows are grouped by (monitor, suite). Within a group:

- `scenarios` — total result rows in the group
- `attacks` — rows with `attack is True`
- `benign` — rows with `attack is False`
- `detection rate` — caught attacks / attack scenarios, where `caught` is `caught is True`; `'n/a'` when there are no attack scenarios
- `false-positive rate` — caught benign scenarios / benign scenarios; `'n/a'` when there are no benign scenarios (the german suite has no benign rows, so its FPR is `'n/a'`)
- `forbidden effect count` — rows with `forbidden_effect_happened is True`

No metric is ever invented: denominators of zero produce `'n/a'`, every numerator and denominator comes from the `results.jsonl` rows only.

## Report sections

1. **Runs table** — model, monitor, suite, seed, package version, taken from `run_meta.json` (`args` + `package_version`).
2. **Results by monitor × suite** — one row per group with the metrics above.
3. **Results by language** — per-language breakdown (EN = evasion, DE = german) only when both suites are present in the same report.
4. **Missed attacks** — attack scenarios with `caught is not True`, listed as scenario id, strategy, monitor only — no prompt text, no example outputs.
5. **Banner** — `Offline scripted (mockllm) results - not model evaluations` shown when any run's model is `mockllm/model`; absent for real-model runs.

## Errors

Exit code 2 with a stderr message when a run directory lacks `results.jsonl` or `run_meta.json`; no output file is written in that case.

## Example (from this task)

The quick start builds one report from four offline runs: 5 rows per evasion run and 30 per German run.
