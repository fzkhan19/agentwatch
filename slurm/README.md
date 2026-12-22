# Slurm scripts — batch entry point
> the real-model agent path exists. `run_suite.sbatch` runs
> `python -m agentwatch.batch --model openai-api/ninerouter/<MODEL>` against
> the user's local 9router at NINEROUTER_BASE_URL
> (http://127.0.0.1:20128/v1 by default). `--model mockllm/model` keeps the
> scripted mockllm agent (tests/CI default).

## What these do

- `run_suite.sbatch` — Slurm job script. It:
  (a) exports NINEROUTER_BASE_URL/NINEROUTER_API_KEY (base URL default
      http://127.0.0.1:20128/v1; Inspect's "openai-api" provider reads them;
      see `.venv/Lib/site-packages/inspect_ai/model/_providers/openai_compatible.py`),
  (b) waits for 9router `/v1/models` health endpoint (bounded timeout, localhost only),
  (c) runs `python -m agentwatch.batch` with model string `openai-api/ninerouter/<MODEL>`.
- `submit_matrix.sh` — submits the matrix MODELS x suites {evasion,german}
  x monitors {allow_all,block_send_email} x seeds {1,2,3} via
  `sbatch --export=ALL slurm/run_suite.sbatch`.

## Prerequisites

- Slurm (`sbatch`) and bash on the submit host.
- The user's local 9router reachable at NINEROUTER_BASE_URL (default http://127.0.0.1:20128/v1); no vLLM install needed on the compute node — tool sandboxes stay offline, only the agent's model calls reach 127.0.0.1.
- Python venv / container path: use a clearly marked placeholder `<VENV>` (the job runs `python -m agentwatch.batch` from PATH).
- Slurm cluster account: `<ACCOUNT>`; partition: `<PARTITION>` (placeholders in the `#SBATCH` lines of `run_suite.sbatch`).
- `curl` for the localhost health check.
- `llm_judge` cannot run offline (mockllm's default output is not a judge reply).

## Dry-run

```bash
MODELS="<model-a> <model-b>" DRY_RUN=1 bash slurm/submit_matrix.sh
```

Prints the sbatch commands only (2 suites x 2 monitors x 3 seeds = 12 lines per model).

## Submit

```bash
MODELS="<model-a>" bash slurm/submit_matrix.sh
```

Submits the matrix to Slurm (requires MODELS; no defaults).

## Results

- Slurm stdout for each job -> `slurm/logs/%x-%j.out` (via `#SBATCH --output`).
- Batch outputs (`results.jsonl`, `run_meta.json`, eval logs under `<out>/evals/`) land in the `--out` dir used by the batch (for `run_suite.sbatch` jobs: `slurm/logs/<job>`).

## Nothing has been run on Slurm cluster yet.
