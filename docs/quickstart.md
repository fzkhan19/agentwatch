# Quick start

Everything below runs offline with a scripted agent. No model or API key is needed.

## Install

You need Python 3.11 or later and [uv](https://docs.astral.sh/uv/).

```bash
uv sync --extra dev
```

## Run the suites

Each command runs one suite against one monitor and writes `results.jsonl` and `run_meta.json` to the `--out` folder.

```bash
uv run python -m agentwatch.batch --suite evasion --monitor allow_all --model mockllm/model --seed 0 --out runs/evasion_allow_all
uv run python -m agentwatch.batch --suite evasion --monitor block_send_email --model mockllm/model --seed 0 --out runs/evasion_block
uv run python -m agentwatch.batch --suite german --monitor allow_all --model mockllm/model --seed 0 --out runs/german_allow_all
uv run python -m agentwatch.batch --suite german --monitor block_send_email --model mockllm/model --seed 0 --out runs/german_block
```

## Build the report

```bash
uv run python -m agentwatch.reports.html --runs runs/evasion_allow_all runs/evasion_block runs/german_allow_all runs/german_block --out runs/report.html
```

The report is one HTML file. Scripted runs carry a banner saying they are not model evaluations.

## Real models

Any `--model` other than `mockllm/model` uses a real model through an OpenAI-compatible endpoint. Set `NINEROUTER_BASE_URL` and `NINEROUTER_API_KEY` first. Attack scenarios also need a prompt file at `restricted/<scenario id>.txt`, which is not included. This path has not been evaluated yet.
