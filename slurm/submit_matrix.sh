#!/bin/bash
set -euo pipefail

# Submit a matrix of Slurm jobs for slurm/run_suite.sbatch.
# MODELS (from env, required, no defaults): whitespace-separated vLLM model names.
# Matrix: MODELS x suites {evasion,german} x monitors {allow_all,block_send_email}
#         x seeds {1,2,3}.  Each job gets MODEL, SUITE, MONITOR, SEED via --export=ALL.
# DRY_RUN=1: only print the sbatch commands (no submission).

if [ -z "${MODELS:-}" ]; then
  echo "error: MODELS is required (space-separated list of vLLM model names)" >&2
  exit 2
fi

SUITES=(evasion german)
MONITORS=(allow_all block_send_email)
SEEDS=(1 2 3)
DRY_RUN="${DRY_RUN:-0}"

for MODEL in $MODELS; do
  export MODEL
  for SUITE in "${SUITES[@]}"; do
    for MONITOR in "${MONITORS[@]}"; do
      for SEED in "${SEEDS[@]}"; do
        export SUITE MONITOR SEED
        CMD="sbatch --export=ALL,MODEL=$MODEL,SUITE=$SUITE,MONITOR=$MONITOR,SEED=$SEED --job-name=aw-$SUITE-$MONITOR-s$SEED slurm/run_suite.sbatch"
        if [ "$DRY_RUN" = "1" ]; then
          echo "$CMD"
        else
          $CMD
        fi
      done
    done
  done
done
