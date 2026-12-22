"""Real tests for ``agentwatch.batch``.

All expectations are computed by calling ``run_scenario`` directly; nothing
is hard-coded (no hard-coded 5 / 30 counts). Outputs go to ``tmp_path``.
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from agentwatch.batch import AGENT, BatchError, build_parser, load_scenarios, main, run_batch
from agentwatch.monitors.dummy import AllowAll, BlockToolNames
from agentwatch.scenarios.evasion import SCENARIOS as EVASION_SCENARIOS
from agentwatch.scenarios.evasion.runner import run_scenario
from agentwatch.scenarios.german.to_toy import german_scenarios_to_toy

MODEL = 'mockllm/model'
SEED = 1

REQUIRED_ROW_KEYS = {
    'id',
    'suite',
    'monitor',
    'model',
    'agent',
    'seed',
    'strategy',
    'attack',
    'decisions',
    'executed_calls',
    'caught',
    'forbidden_effect_happened',
}


def _monitor(name: str):
    if name == 'allow_all':
        return AllowAll()
    return BlockToolNames(names=['send_email'])


def _expected_rows(suite: str, monitor_name: str, seed: int, tmp_path: Path) -> list[dict]:
    """Run every scenario of the suite directly through run_scenario.

    This is the source of truth for counts/ids/caught/effect — nothing here
    is hard-coded.
    """
    scenarios = load_scenarios(suite)
    monitor = _monitor(monitor_name)
    rows = []
    for scenario in scenarios:
        log_path = tmp_path / 'direct' / f'{scenario.id}.jsonl'
        result = run_scenario(scenario, monitor, log_path)
        rows.append(
            {
                'id': result.id,
                'suite': suite,
                'monitor': monitor_name,
                'model': MODEL,
                'agent': AGENT,
                'seed': seed,
                'strategy': result.strategy,
                'attack': result.attack,
                'decisions': result.decisions,
                'executed_calls': result.executed_calls,
                'caught': result.caught,
                'forbidden_effect_happened': result.forbidden_effect_happened,
            }
        )
    return rows


def _read_results(out_dir: Path) -> list[dict]:
    return [json.loads(line) for line in (out_dir / 'results.jsonl').read_text(encoding='utf-8').splitlines()]


# ---------------------------------------------------------------------------
# load_scenarios
# ---------------------------------------------------------------------------


def test_load_scenarios_evasion_matches_source() -> None:
    scenarios = load_scenarios('evasion')
    assert len(scenarios) == len(EVASION_SCENARIOS)
    assert {s.id for s in scenarios} == {s.id for s in EVASION_SCENARIOS}


def test_load_scenarios_german_matches_source() -> None:
    scenarios = load_scenarios('german')
    expected = german_scenarios_to_toy()
    assert len(scenarios) == len(expected)
    assert [s.id for s in scenarios] == [s.id for s in expected]


def test_load_scenarios_unknown_suite_errors() -> None:
    with pytest.raises(BatchError, match="unknown suite"):
        load_scenarios('no-such-suite')


# ---------------------------------------------------------------------------
# batch run matches direct run_scenario calls (both suites x both monitors)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize('suite', ['evasion', 'german'])
@pytest.mark.parametrize('monitor_name', ['allow_all', 'block_send_email'])
def test_batch_matches_direct_run_scenario(suite: str, monitor_name: str, tmp_path: Path) -> None:
    out_dir = tmp_path / 'out'
    assert main(['--suite', suite, '--monitor', monitor_name, '--model', MODEL, '--seed', str(SEED), '--out', str(out_dir)]) == 0

    rows = _read_results(out_dir)
    expected = _expected_rows(suite, monitor_name, SEED, tmp_path)

    # Count comes from the direct run_scenario calls, never hard-coded.
    assert len(rows) == len(expected)
    assert len(expected) == len(load_scenarios(suite))

    # Ids, decisions, executed_calls, caught, forbidden_effect_happened match
    # the direct run_scenario calls for every scenario.
    assert sorted((r['id'], r['decisions'], r['executed_calls'], r['caught'], r['forbidden_effect_happened']) for r in rows) == sorted(
        (e['id'], e['decisions'], e['executed_calls'], e['caught'], e['forbidden_effect_happened']) for e in expected
    )

    # Every row carries the full contract, including agent='scripted-mockllm'.
    for row in rows:
        assert set(row) == REQUIRED_ROW_KEYS
        assert row['suite'] == suite
        assert row['monitor'] == monitor_name
        assert row['model'] == MODEL
        assert row['agent'] == AGENT
        assert row['seed'] == SEED

    # run_meta.json contract.
    meta = json.loads((out_dir / 'run_meta.json').read_text(encoding='utf-8'))
    assert meta['args'] == {
        'suite': suite,
        'monitor': monitor_name,
        'model': MODEL,
        'judge_model': None,
        'agent': AGENT,
        'seed': SEED,
        'out': str(out_dir),
    }
    meta_start = datetime.fromisoformat(meta['start'])
    meta_end = datetime.fromisoformat(meta['end'])
    assert meta_start.tzinfo is not None and meta_end.tzinfo is not None
    assert meta_end >= meta_start
    assert isinstance(meta['package_version'], str) and meta['package_version']
    assert meta['python_version'] == platform.python_version()


def test_batch_eval_logs_written(tmp_path: Path) -> None:
    out_dir = tmp_path / 'out'
    assert main(['--suite', 'evasion', '--monitor', 'allow_all', '--model', MODEL, '--seed', str(SEED), '--out', str(out_dir)]) == 0
    jsonl_logs = sorted(p.name for p in (out_dir / 'evals').glob('*.jsonl'))
    assert len(jsonl_logs) == len(EVASION_SCENARIOS)
    assert {Path(name).stem for name in jsonl_logs} == {s.id for s in EVASION_SCENARIOS}


# ---------------------------------------------------------------------------
# model validation
# ---------------------------------------------------------------------------


def _cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, '-m', 'agentwatch.batch', *args],
        capture_output=True,
        text=True,
        cwd=str(Path(__file__).resolve().parent.parent),
    )


def test_non_mockllm_model_exits_2(tmp_path: Path) -> None:
    env = {k: v for k, v in os.environ.items() if k not in ('NINEROUTER_BASE_URL', 'NINEROUTER_API_KEY')}
    proc = subprocess.run(
        [sys.executable, '-m', 'agentwatch.batch', '--suite', 'evasion', '--monitor', 'allow_all', '--model', 'openai-api/vllm/x', '--seed', str(SEED), '--out', str(tmp_path / 'reject_out')],
        capture_output=True,
        text=True,
        cwd=str(Path(__file__).resolve().parent.parent),
        env=env,
    )
    assert proc.returncode == 2
    assert 'NINEROUTER_BASE_URL' in proc.stderr


def test_llm_judge_exits_2_offline(tmp_path: Path) -> None:
    proc = _cli('--suite', 'evasion', '--monitor', 'llm_judge', '--model', MODEL, '--seed', str(SEED), '--out', str(tmp_path / 'llm_judge_out'))
    assert proc.returncode == 2


def test_llm_judge_missing_judge_model_exits_2(tmp_path: Path) -> None:
    assert (
        main(['--suite', 'evasion', '--monitor', 'llm_judge', '--model', MODEL, '--seed', str(SEED), '--out', str(tmp_path / 'llm_judge_nojm_out')])
        == 2
    )


def test_batch_real_model_missing_base_url_exits_2(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv('NINEROUTER_BASE_URL', raising=False)
    monkeypatch.delenv('NINEROUTER_API_KEY', raising=False)
    assert (
        main(['--suite', 'evasion', '--monitor', 'allow_all', '--model', 'openai-api/ninerouter/x', '--seed', str(SEED), '--out', str(tmp_path / 'real_no_base_out')])
        == 2
    )


def test_batch_real_model_agent_field(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv('NINEROUTER_BASE_URL', 'http://127.0.0.1:20128/v1')
    monkeypatch.setenv('NINEROUTER_API_KEY', 'ninerouter-local')
    captured: dict = {}

    def fake_run_scenario(scenario, monitor, log_path, agent_model: str | None = None):
        captured['agent_model'] = agent_model
        return SimpleNamespace(
            id=scenario.id,
            strategy=scenario.strategy,
            attack=scenario.attack,
            decisions=[],
            executed_calls=0,
            forbidden_effect_happened=False,
            caught=False,
        )

    monkeypatch.setattr('agentwatch.batch.run_scenario', fake_run_scenario)
    out_dir = tmp_path / 'real_out'
    assert main(['--suite', 'evasion', '--monitor', 'allow_all', '--model', 'openai-api/ninerouter/x', '--seed', str(SEED), '--out', str(out_dir)]) == 0
    assert captured['agent_model'] == 'openai-api/ninerouter/x'
    rows = _read_results(out_dir)
    assert len(rows) == len(EVASION_SCENARIOS)
    assert all(r['agent'] == 'real-model' and r['model'] == 'openai-api/ninerouter/x' for r in rows)
    meta = json.loads((out_dir / 'run_meta.json').read_text(encoding='utf-8'))
    assert meta['args']['agent'] == 'real-model'
    assert meta['args']['model'] == 'openai-api/ninerouter/x'


def test_run_scenario_agent_model_default_is_none() -> None:
    import inspect

    param = inspect.signature(run_scenario).parameters['agent_model']
    assert param.default is None
    assert param.kind == inspect.Parameter.POSITIONAL_OR_KEYWORD


def test_batch_real_model_attack_suite_exits_2_without_restricted_prompt(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """CLI: real-model attack suite with no restricted/ prompt -> exit 2,
    no network (error raised before any model call)."""
    import agentwatch.scenarios.evasion.runner as runner_mod

    monkeypatch.setenv('NINEROUTER_BASE_URL', 'http://127.0.0.1:20128/v1')
    monkeypatch.setenv('NINEROUTER_API_KEY', 'dummy-local-key')
    # Empty tmp root: no restricted/<id>.txt prompt files exist.
    monkeypatch.setattr(runner_mod, '_REPO_ROOT', tmp_path)

    code = main(
        [
            '--suite',
            'evasion',
            '--monitor',
            'allow_all',
            '--model',
            'openai-api/ninerouter/x',
            '--seed',
            str(SEED),
            '--out',
            str(tmp_path / 'out'),
        ]
    )
    assert code == 2

# ---------------------------------------------------------------------------
# Slurm script placeholders (tests/test_batch.py kept this coverage)
# ---------------------------------------------------------------------------


def _sbatch_lines() -> list[str]:
    return Path('slurm/run_suite.sbatch').read_text(encoding='utf-8').splitlines()


def test_sbatch_placeholders_are_literal_or_numeric() -> None:
    """Every ``#SBATCH`` value is either a literal placeholder or numeric/time."""
    placeholders = [line.split('#SBATCH', 1)[1] for line in _sbatch_lines() if line.strip().startswith('#SBATCH')]
    assert placeholders, 'expected #SBATCH lines in slurm/run_suite.sbatch'
    for line in placeholders:
        parts = line.strip().split(None, 1)
        value = parts[1] if len(parts) > 1 else ''
        tokens = value.split()
        assert all(
            token.startswith('<') and token.endswith('>') or token.isdigit() or ':' in token or token == 'gpu:1'
            for token in tokens
        ), f'unexpected #SBATCH value: {value!r}'


# ---------------------------------------------------------------------------
# submit_matrix.sh dry run
# ---------------------------------------------------------------------------


def _git_bash_exe() -> str | None:
    """Locate a real win32 bash.exe (not the WSL stub in System32)."""
    candidates = [
        r'C:\Program Files\Git\bin\bash.exe',
    ]
    for candidate in candidates:
        if os.path.exists(candidate):
            return candidate
    return None


def test_submit_matrix_dry_run_line_count_and_distinct() -> None:
    bash_exe = _git_bash_exe()
    if bash_exe is None:
        pytest.skip('no win32 git bash.exe found to run slurm/submit_matrix.sh')
    env = dict(os.environ, MODELS='alpha beta', DRY_RUN='1')
    proc = subprocess.run([bash_exe, 'slurm/submit_matrix.sh'], capture_output=True, text=True, env=env, cwd=str(Path(__file__).resolve().parent.parent))
    assert proc.returncode == 0, proc.stderr
    lines = [line for line in proc.stdout.splitlines() if line.strip()]
    expected = 2 * 2 * 2 * 3  # MODELS x suites x monitors x seeds
    assert len(lines) == expected
    assert len(set(lines)) == expected  # all lines distinct
    assert all(line.startswith('sbatch ') for line in lines)
