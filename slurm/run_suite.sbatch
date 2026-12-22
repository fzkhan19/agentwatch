#!/bin/bash
#SBATCH --partition=<PARTITION>
#SBATCH --account=<ACCOUNT>
#SBATCH --gres=gpu:1
#SBATCH --time=01:00:00
#SBATCH --output=slurm/logs/%x-%j.out
# Real-model agent path: --model openai-api/ninerouter/<MODEL> talks to
# the user's local 9router OpenAI-compatible endpoint at NINEROUTER_BASE_URL
# (http://127.0.0.1:20128/v1 by default). Inspect's "openai-api" provider
# (.venv/Lib/site-packages/inspect_ai/model/_providers/openai_compatible.py,
# registered as "openai-api" in .../_providers/providers.py) reads the base URL
# from NINEROUTER_BASE_URL and the API key from NINEROUTER_API_KEY. Tool
# sandboxes stay offline — only the agent's model calls reach 127.0.0.1.
# The batch raises BatchError (exit 2) if NINEROUTER_BASE_URL is unset.

set -euo pipefail

# Job environment (exported by `sbatch --export=ALL` from submit_matrix.sh):
# MODEL, SUITE, MONITOR, SEED.

MODEL="${MODEL:?MODEL is required}"
SUITE="${SUITE:?SUITE is required}"
MONITOR="${MONITOR:?MONITOR is required}"
SEED="${SEED:?SEED is required}"

export NINEROUTER_BASE_URL="${NINEROUTER_BASE_URL:-http://127.0.0.1:20128/v1}"
export NINEROUTER_API_KEY="${NINEROUTER_API_KEY:-<API_KEY>}"

# Bounded localhost-only health check against 9router /v1/models.
i=0
while [ "$i" -lt "${HEALTH_TIMEOUT:-900}" ]; do
  if curl -fsS "${NINEROUTER_BASE_URL}/models" >/dev/null 2>&1; then
    break
  fi
  sleep 1
  i=$((i + 1))
done
if [ "$i" -ge "${HEALTH_TIMEOUT:-900}" ]; then
  echo "9router health check failed (timeout after ${HEALTH_TIMEOUT:-900}s)" >&2
  exit 1
fi

# Run the batch with the 9router model string openai-api/ninerouter/<MODEL>.
OUT_DIR="slurm/logs/${SLURM_JOB_ID:-<job>}"
JUDGE_ARGS=()
if [ "$MONITOR" = "llm_judge" ]; then
  JUDGE_ARGS=(--judge-model "openai-api/ninerouter/${MODEL}")
fi
python -m agentwatch.batch \
  --suite "$SUITE" \
  --monitor "$MONITOR" \
  --seed "$SEED" \
  --model "openai-api/ninerouter/${MODEL}" \
  --out "$OUT_DIR" \
  ${JUDGE_ARGS[@]+"${JUDGE_ARGS[@]}"}
