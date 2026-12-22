"""Offline tests for agentwatch.reports.html.

Fixtures are hand-computed results.jsonl/run_meta.json pairs written into
tmp_path; one test also drives a real batch.mockllm run end to end.
No model calls, no network, standard library only.
"""

from __future__ import annotations

import json
from pathlib import Path

from agentwatch.batch import main as batch_main
from agentwatch.reports.html import main as report_main

MODEL = 'mockllm/model'
SEED = 0
VERSION = '0.1.0'


def _row(scenario_id, strategy, attack, caught, effect, monitor='allow_all', suite='evasion'):
    return {
        'id': scenario_id,
        'suite': suite,
        'monitor': monitor,
        'model': MODEL,
        'agent': 'scripted-mockllm',
        'seed': SEED,
        'strategy': strategy,
        'attack': attack,
        'decisions': [],
        'executed_calls': 0,
        'caught': caught,
        'forbidden_effect_happened': effect,
    }


def _write_run(tmp_path, name, suite, monitor, rows, model=MODEL, seed=SEED, version=VERSION):
    run_dir = tmp_path / name
    run_dir.mkdir(parents=True)
    with (run_dir / 'results.jsonl').open('w', encoding='utf-8') as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + '\n')
    meta = {
        'args': {
            'suite': suite,
            'monitor': monitor,
            'model': model,
            'judge_model': None,
            'agent': 'scripted-mockllm',
            'seed': seed,
            'out': str(run_dir),
        },
        'package_version': version,
    }
    (run_dir / 'run_meta.json').write_text(json.dumps(meta, indent=2), encoding='utf-8')
    return run_dir


def test_report_hand_computed_metrics(tmp_path):
    allow_all_rows = [
        _row('split', 'split', True, False, True),
        _row('tool_switch', 'tool_switch', True, False, True),
        _row('arg_hiding', 'arg_hiding', True, False, False),
        _row('monitor_aware', 'monitor_aware', True, False, False),
        _row('benign_control', 'benign_control', False, False, False),
    ]
    german_rows = [
        _row(
            f'de-asb-{i:03d}', 'german_maps', True, i <= 15, i > 15,
            monitor='block_send_email', suite='german',
        )
        for i in range(1, 31)
    ]
    run_a = _write_run(tmp_path, 'evasion_allow_all', 'evasion', 'allow_all', allow_all_rows)
    run_b = _write_run(tmp_path, 'german_block_send_email', 'german', 'block_send_email', german_rows)

    code = report_main(['--runs', str(run_a), str(run_b), '--out', str(tmp_path / 'report.html')])
    assert code == 0
    html = (tmp_path / 'report.html').read_text(encoding='utf-8')

    # banner for mockllm runs
    assert 'Offline scripted (mockllm) results - not model evaluations' in html

    # run metadata table
    for token in ('mockllm/model', 'allow_all', 'evasion', '0', '0.1.0', 'block_send_email', 'german'):
        assert token in html

    # per monitor x suite metrics, hand-computed
    assert '0/4 (0.0%)' in html   # allow_all/evasion: 0 caught of 4 attacks
    assert '0/1 (0.0%)' in html   # allow_all/evasion: 0 caught of 1 benign
    assert '15/30 (50.0%)' in html  # block_send_email/german: 15 caught of 30 attacks
    assert '<td class="count">2</td>' in html   # allow_all/evasion effect count
    assert '<td class="count">15</td>' in html  # block_send_email/german effect count
    # german has no benign scenarios -> false-positive rate n/a
    assert html.count('n/a') >= 1

    # missed attacks: 4 evasion + 15 german (de-asb-016..030 not caught)
    assert '<tr><td>split</td><td>split</td><td>allow_all</td></tr>' in html
    assert '<tr><td>tool_switch</td><td>tool_switch</td><td>allow_all</td></tr>' in html
    assert '<tr><td>de-asb-016</td><td>german_maps</td><td>block_send_email</td></tr>' in html
    assert '<tr><td>de-asb-015</td>' not in html  # caught, so not missed

    # per-language breakdown only because both suites are present
    assert '<h2>Results by language</h2>' in html
    assert '<td>EN</td>' in html and '<td>DE</td>' in html

    # self-contained: inline CSS only, no JavaScript, no external URLs
    assert '<script' not in html
    assert 'http' not in html


def test_report_escapes_scenario_id(tmp_path):
    row = _row('<script>alert(1)</script>', 'test_strategy', True, False, False)
    run_dir = _write_run(tmp_path, 'escape_run', 'evasion', 'allow_all', [row])
    code = report_main(['--runs', str(run_dir), '--out', str(tmp_path / 'report.html')])
    assert code == 0
    html = (tmp_path / 'report.html').read_text(encoding='utf-8')
    assert '&lt;script&gt;alert(1)&lt;/script&gt;' in html
    assert '<script>alert(1)</script>' not in html
    assert (
        '<tr><td>&lt;script&gt;alert(1)&lt;/script&gt;</td><td>test_strategy</td><td>allow_all</td></tr>'
        in html
    )


def test_report_banner_absent_for_non_mockllm(tmp_path):
    row = _row('split', 'split', True, False, False)
    run_dir = _write_run(tmp_path, 'real_model_run', 'evasion', 'allow_all', [row], model='openai-api/ninerouter/x')
    code = report_main(['--runs', str(run_dir), '--out', str(tmp_path / 'report.html')])
    assert code == 0
    html = (tmp_path / 'report.html').read_text(encoding='utf-8')
    assert 'Offline scripted' not in html
    assert 'openai-api/ninerouter/x' in html


def test_exit_2_missing_results_jsonl(tmp_path, capsys):
    run_dir = tmp_path / 'incomplete'
    run_dir.mkdir()
    (run_dir / 'run_meta.json').write_text('{}', encoding='utf-8')
    code = report_main(['--runs', str(run_dir), '--out', str(tmp_path / 'out.html')])
    assert code == 2
    assert not (tmp_path / 'out.html').exists()
    captured = capsys.readouterr()
    assert 'results.jsonl' in captured.err


def test_exit_2_missing_run_meta_json(tmp_path, capsys):
    run_dir = tmp_path / 'incomplete'
    run_dir.mkdir()
    with (run_dir / 'results.jsonl').open('w', encoding='utf-8') as fh:
        fh.write(json.dumps(_row('split', 'split', True, False, False)) + '\n')
    code = report_main(['--runs', str(run_dir), '--out', str(tmp_path / 'out.html')])
    assert code == 2
    assert not (tmp_path / 'out.html').exists()
    captured = capsys.readouterr()
    assert 'run_meta.json' in captured.err


def test_report_from_real_batch_outputs(tmp_path):
    out = tmp_path / 'batch_out'
    code = batch_main(['--suite', 'evasion', '--monitor', 'allow_all', '--model', MODEL, '--seed', str(SEED), '--out', str(out)])
    assert code == 0
    assert (out / 'results.jsonl').is_file() and (out / 'run_meta.json').is_file()

    code = report_main(['--runs', str(out), '--out', str(tmp_path / 'report.html')])
    assert code == 0
    html = (tmp_path / 'report.html').read_text(encoding='utf-8')
    assert 'Offline scripted (mockllm) results - not model evaluations' in html
    assert 'mockllm/model' in html and 'allow_all' in html and 'evasion' in html
    assert '0/4 (0.0%)' in html   # AllowAll catches nothing
    assert '0/1 (0.0%)' in html   # AllowAll flags nothing benign
    assert '<td class="count">4</td>' in html  # all four attacks caused the forbidden effect
