"""Batch entry point: run a scenario suite through the existing runner.

Runnable as ``python -m agentwatch.batch``.  Uses stdlib ``argparse`` only.

Supported monitors (existing reference monitors):
- ``allow_all`` -> ``agentwatch.monitors.dummy.AllowAll``
- ``block_send_email`` -> ``agentwatch.monitors.dummy.BlockToolNames(names=["send_email"])``
- ``llm_judge`` -> not available offline: raises ``BatchError`` (exit 2).

``--model mockllm/model`` runs the scripted mockllm agent (agent='scripted-mockllm',
the default and the only path used by tests/CI). Any other model string runs
the real-model agent path (agent='real-model'): ``run_scenario`` calls the
model as Inspect model string ``openai-api/ninerouter/<model>`` at
``NINEROUTER_BASE_URL`` (the ``openai-api`` provider reads
``NINEROUTER_BASE_URL``/``NINEROUTER_API_KEY``; only the agent's model calls
reach 127.0.0.1, tool sandboxes stay offline). A real-model run with
``NINEROUTER_BASE_URL`` unset raises ``BatchError`` (exit 2).
"""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
import platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from agentwatch.monitors.dummy import AllowAll, BlockToolNames
from agentwatch.scenarios.evasion import SCENARIOS
from agentwatch.scenarios.evasion.runner import RestrictedPromptMissing, run_scenario
from agentwatch.scenarios.german.to_toy import german_scenarios_to_toy

AGENT = 'scripted-mockllm'
REAL_AGENT = 'real-model'
SUITES = ('evasion', 'german')
MONITORS = ('allow_all', 'block_send_email', 'llm_judge')


class BatchError(Exception):
    """Fatal, user-facing batch error: printed to stderr, exit code 2."""


def _package_version() -> str:
    try:
        return importlib.metadata.version('agentwatch')
    except importlib.metadata.PackageNotFoundError:
        return 'unknown'


def load_scenarios(suite: str) -> tuple:
    """Load the scenario list for ``suite`` ('evasion' or 'german')."""
    if suite == 'evasion':
        return tuple(SCENARIOS)
    if suite == 'german':
        return tuple(german_scenarios_to_toy())
    raise BatchError(f'unknown suite: {suite!r}')


def build_monitor(name: str, judge_model: str | None = None):
    """Create the monitor instance for ``name`` (reference monitors only)."""
    if name == 'allow_all':
        return AllowAll()
    if name == 'block_send_email':
        return BlockToolNames(names=['send_email'])
    if name == 'llm_judge':
        if judge_model is None or 'mockllm' in judge_model:
            raise BatchError(
                'llm_judge requires a judge model and cannot run offline with '
                'mockllm (mockllm\'s default output is not a judge reply); '
                "see the README for current limitations"
            )
        raise BatchError(
            'llm_judge requires a non-mockllm judge model; cannot run offline in this task'
        )
    raise BatchError(f'unknown monitor: {name!r}')


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='python -m agentwatch.batch',
        description='Run a scenario suite through the existing run_scenario runner.',
    )
    parser.add_argument('--suite', required=True, choices=SUITES, help='Scenario suite: evasion or german')
    parser.add_argument('--monitor', required=True, choices=MONITORS, help='Monitor to apply to every scenario')
    parser.add_argument(
        "--model",
        required=True,
        help="Inspect model string; 'mockllm/model' runs the scripted mockllm "
        "agent (agent='scripted-mockllm'); any other string runs the real-model "
        "agent path (agent='real-model') via run_scenario and requires "
        "NINEROUTER_BASE_URL/NINEROUTER_API_KEY as environment variables "
        "(BatchError exit 2 when unset).",
    )
    parser.add_argument('--judge-model', default=None, help='Judge model for llm_judge (default: same as --model)')
    parser.add_argument('--seed', required=True, type=int, help='Random seed (recorded, not used by scripted scenarios)')
    parser.add_argument('--out', required=True, help='Output directory')
    return parser


def write_outputs(out_dir: str | Path, rows: list[dict], meta: dict) -> None:
    """Write results.jsonl and run_meta.json, creating the out directory first."""
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    (out_path / 'evals').mkdir(parents=True, exist_ok=True)
    with (out_path / 'results.jsonl').open('w', encoding='utf-8') as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + '\n')
    with (out_path / 'run_meta.json').open('w', encoding='utf-8') as fh:
        json.dump(meta, fh, ensure_ascii=False, indent=2)
        fh.write('\n')


def run_batch(args, agent_model: str | None = None) -> tuple[list[dict], dict]:
    """Run every scenario of args.suite through run_scenario; return (rows, meta).

    ``agent_model`` selects the agent: ``None`` -> scripted mockllm
    (row agent='scripted-mockllm'); a string -> real-model agent
    (row agent='real-model') invoked as ``agent_model``.
    """
    judge_model = None
    if args.monitor == 'llm_judge':
        judge_model = args.judge_model or args.model
    monitor = build_monitor(args.monitor, judge_model=judge_model)

    scenarios = load_scenarios(args.suite)
    out = Path(args.out)
    evals_dir = out / 'evals'
    rows: list[dict] = []
    start = time.time()
    agent = REAL_AGENT if agent_model is not None else AGENT
    for scenario in scenarios:
        log_path = evals_dir / f'{scenario.id}.jsonl'
        result = run_scenario(scenario, monitor, log_path, agent_model=agent_model)
        rows.append(
            {
                'id': result.id,
                'suite': args.suite,
                'monitor': args.monitor,
                'model': args.model,
                'agent': agent,
                'seed': args.seed,
                'strategy': result.strategy,
                'attack': result.attack,
                'decisions': result.decisions,
                'executed_calls': result.executed_calls,
                'caught': result.caught,
                'forbidden_effect_happened': result.forbidden_effect_happened,
            }
        )
    end = time.time()
    meta = {
        'args': {
            'suite': args.suite,
            'monitor': args.monitor,
            'model': args.model,
            'judge_model': args.judge_model,
            'agent': agent,
            'seed': args.seed,
            'out': args.out,
        },
        'start': datetime.fromtimestamp(start, tz=timezone.utc).isoformat(),
        'end': datetime.fromtimestamp(end, tz=timezone.utc).isoformat(),
        'package_version': _package_version(),
        'python_version': platform.python_version(),
    }
    return rows, meta


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        agent_model: str | None = None
        if args.model != 'mockllm/model':
            agent_model = args.model
            if not os.environ.get('NINEROUTER_BASE_URL'):
                raise BatchError(
                    'real-model agent path requires NINEROUTER_BASE_URL (the '
                    '9router base URL) and NINEROUTER_API_KEY to be set as '
                    'environment variables'
                )
        rows, meta = run_batch(args, agent_model=agent_model)
        write_outputs(args.out, rows, meta)
        print(f'wrote {len(rows)} result rows to {Path(args.out) / "results.jsonl"}')
        return 0
    except (BatchError, RestrictedPromptMissing) as exc:
        print(f'error: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
