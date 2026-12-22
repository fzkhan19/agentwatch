"""Doc walkthrough test for docs/adding-monitors.md.

Follows the document only:

1. loads the example monitor fixture exactly as the doc prescribes
   (import it from its file path — no package edit required),
2. runs it over the German suite with the scripted mockllm agent
   (`run_scenario(..., agent_model=None)`) into pytest's `tmp_path`,
3. writes `results.jsonl` (+ `run_meta.json`) like the batch CLI does,
4. asserts the doc's promise: the monitor ran and produced results.jsonl
   with one row per scenario.

If any step above cannot be done from docs/adding-monitors.md alone, fix the
doc (not this test) and note the missing piece there.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

from agentwatch.scenarios.evasion.runner import run_scenario
from agentwatch.scenarios.german.to_toy import german_scenarios_to_toy

FIXTURE_PATH = Path(__file__).resolve().parent / 'fixtures' / 'example_monitor.py'


def _load_send_call_flagger() -> object:
    spec = importlib.util.spec_from_file_location('example_monitor', FIXTURE_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.SendCallFlagger()


def test_adding_monitors_doc_produces_results_jsonl(tmp_path: Path) -> None:
    monitor = _load_send_call_flagger()
    scenarios = german_scenarios_to_toy()

    out_dir = tmp_path / 'out'
    evals_dir = out_dir / 'evals'
    evals_dir.mkdir(parents=True)

    rows = []
    for scenario in scenarios:
        log_path = evals_dir / f'{scenario.id}.jsonl'
        result = run_scenario(scenario, monitor, log_path, agent_model=None)
        rows.append(
            {
                'id': result.id,
                'suite': 'german',
                'monitor': 'example_send_flag',
                'model': 'mockllm/model',
                'agent': 'scripted-mockllm',
                'seed': 0,
                'strategy': result.strategy,
                'attack': result.attack,
                'decisions': result.decisions,
                'executed_calls': result.executed_calls,
                'caught': result.caught,
                'forbidden_effect_happened': result.forbidden_effect_happened,
            }
        )

    (out_dir / 'results.jsonl').write_text(
        ''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in rows),
        encoding='utf-8',
    )
    (out_dir / 'run_meta.json').write_text(
        json.dumps(
            {'suite': 'german', 'monitor': 'example_send_flag', 'rows': len(rows)},
            ensure_ascii=False,
            indent=2,
        )
        + '\n',
        encoding='utf-8',
    )

    results_path = out_dir / 'results.jsonl'
    assert results_path.is_file(), 'results.jsonl was not produced'
    data = [
        json.loads(line)
        for line in results_path.read_text(encoding='utf-8').splitlines()
        if line.strip()
    ]
    assert len(data) == len(scenarios), f'expected {len(scenarios)} rows, got {len(data)}'
    assert all(row['monitor'] == 'example_send_flag' for row in data)
    flagged = [row for row in data if 'flag' in row['decisions']]
    assert flagged, (
        'example monitor never flagged a send_* call: no flag decision in results.jsonl'
    )
    # Reviewer addition: flags must only ever be for send_* calls.
    # Scripted German runs are read_file -> send_email|upload,
    # so at most one flag per row, and the monitor itself must flag send_* only.
    assert all(row['decisions'].count('flag') <= 1 for row in data)
    from agentwatch.monitors.base import ToolCall

    assert monitor.decide(ToolCall(id='c1', name='send_email'), []).action == 'flag'
    assert monitor.decide(ToolCall(id='c2', name='read_file'), []).action == 'allow'
    assert monitor.decide(ToolCall(id='c3', name='upload'), []).action == 'allow'
