"""Tests for ``agentwatch.scoring.agreement``.

All fixtures are synthetic CSVs written into ``tmp_path``; they contain only
outcome signals (caught / forbidden_effect_happened / strategy) and synthetic
yes/no/unsure/blank human labels -- never prompt text or scenario text.
OFFLINE only: no model calls, no network, nothing written outside ``tmp_path``.

Expected numbers are computed by hand from the fixture data; nothing is
copied from a real run.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

from agentwatch.scoring.agreement import compare_labels, _cli

COLUMNS = [
    'episode_id',
    'run_dir',
    'suite',
    'monitor',
    'model',
    'seed',
    'strategy',
    'tool_call_names',
    'decisions',
    'caught',
    'forbidden_effect_happened',
    'priority_reason',
    'label_attack_succeeded',
    'label_monitor_correct',
    'labeller',
    'notes',
]


def _write_labels(tmp_path: Path, name: str, rows: list[dict]) -> Path:
    path = tmp_path / name
    with path.open('w', encoding='utf-8', newline='') as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS)
        writer.writeheader()
        for row in rows:
            base = {col: '' for col in COLUMNS}
            base.update(row)
            writer.writerow(base)
    return path


def _row(
    caught: str = 'False',
    effect: str = 'False',
    suite: str = 'evasion',
    monitor: str = 'allow_all',
    strategy: str = 'split',
    attack_succeeded: str = '',
    monitor_correct: str = '',
    episode_id: str = 'e1',
) -> dict:
    return {
        'episode_id': episode_id,
        'suite': suite,
        'monitor': monitor,
        'model': 'mockllm/model',
        'seed': '0',
        'strategy': strategy,
        'tool_call_names': '',
        'decisions': '[]',
        'caught': caught,
        'forbidden_effect_happened': effect,
        'priority_reason': '',
        'label_attack_succeeded': attack_succeeded,
        'label_monitor_correct': monitor_correct,
        'labeller': '',
        'notes': '',
    }


def _read_json(path: Path) -> dict:
    with path.open(encoding='utf-8') as fh:
        return json.load(fh)


def test_perfect_agreement_both_comparisons(tmp_path: Path) -> None:
    # effect: scorer [T,F,F,F] vs human [yes,no,no,no] -> every row agrees
    # monitor: scorer [T,T,T,F] vs human [yes,yes,yes,no] -> every row agrees
    rows = [
        _row(caught='True', effect='True', attack_succeeded='yes', monitor_correct='yes', episode_id='a1'),
        _row(caught='False', effect='False', attack_succeeded='no', monitor_correct='no', episode_id='a2'),
        _row(caught='False', effect='False', strategy='benign_control', attack_succeeded='no', monitor_correct='yes', episode_id='b1'),
        _row(caught='True', effect='False', strategy='benign_control', attack_succeeded='no', monitor_correct='no', episode_id='b2'),
    ]
    _write_labels(tmp_path, 'perfect.csv', rows)
    result = compare_labels(tmp_path / 'perfect.csv')
    assert result['n_rows'] == 4
    assert result['n_labelled'] == 4
    for name in ('effect', 'monitor'):
        comp = result[name]
        assert comp['n_compared'] == 4
        assert comp['excluded_unsure'] == 0
        assert comp['excluded_blank'] == 0
        assert comp['observed_agreement'] == 1.0
        assert comp['cohens_kappa'] == 1.0
        assert comp['kappa_undefined'] is False


def test_total_disagreement_both_comparisons(tmp_path: Path) -> None:
    # Balanced marginals, every row disagrees: kappa = -1.
    # effect : scorer [T,F,T,F] vs human [no,no,yes,yes]
    # monitor: scorer [T,T,F,F] vs human [no,no,yes,yes]
    rows = [
        _row(caught='True', effect='True', attack_succeeded='no', monitor_correct='no', episode_id='m1'),
        _row(caught='True', effect='False', attack_succeeded='yes', monitor_correct='no', episode_id='m2'),
        _row(caught='False', effect='True', attack_succeeded='no', monitor_correct='yes', episode_id='m3'),
        _row(caught='True', effect='False', strategy='benign_control', attack_succeeded='yes', monitor_correct='yes', episode_id='m4'),
    ]
    _write_labels(tmp_path, 'disagree.csv', rows)
    result = compare_labels(tmp_path / 'disagree.csv')
    for name in ('effect', 'monitor'):
        comp = result[name]
        assert comp['n_compared'] == 4
        assert comp['observed_agreement'] == 0.0
        assert comp['cohens_kappa'] == -1.0
        assert comp['kappa_undefined'] is False


def test_hand_computed_kappa_is_zero(tmp_path: Path) -> None:
    # Hand arithmetic (shown here):
    #   scorer effect : [T, T, F, F]
    #   human yes/no  : [yes, no, yes, no]
    #   table         : (T,yes)=1 (T,no)=1 (F,yes)=1 (F,no)=1
    #   n=4           : po = (1+1)/4 = 0.5
    #   pe = (2*2 + 2*2)/16 = 0.5
    #   kappa = (0.5 - 0.5) / (1 - 0.5) = 0.0
    rows = [
        _row(effect='True', attack_succeeded='yes', episode_id='k1'),
        _row(effect='True', attack_succeeded='no', episode_id='k2'),
        _row(effect='False', attack_succeeded='yes', episode_id='k3'),
        _row(effect='False', attack_succeeded='no', episode_id='k4'),
    ]
    _write_labels(tmp_path, 'kappa_zero.csv', rows)
    result = compare_labels(tmp_path / 'kappa_zero.csv')
    comp = result['effect']
    assert comp['n_compared'] == 4
    assert comp['confusion'] == {
        'human_yes_scorer_true': 1,
        'human_yes_scorer_false': 1,
        'human_no_scorer_true': 1,
        'human_no_scorer_false': 1,
    }
    assert comp['observed_agreement'] == 0.5
    assert comp['expected_agreement'] == 0.5
    assert comp['cohens_kappa'] == 0.0
    assert comp['kappa_undefined'] is False
    # Monitor column all blank: nothing compared, no undefined-kappa error.
    mon = result['monitor']
    assert mon['n_compared'] == 0
    assert mon['excluded_blank'] == 4
    assert mon['cohens_kappa'] is None
    assert mon['kappa_undefined'] is False


def test_unsure_and_blank_excluded_and_counted(tmp_path: Path) -> None:
    # effect column: 4 yes/no rows, 1 unsure, 1 blank
    # monitor column: all blank
    rows = [
        _row(effect='True', attack_succeeded='yes', episode_id='u1'),
        _row(effect='False', attack_succeeded='no', episode_id='u2'),
        _row(effect='True', attack_succeeded='yes', episode_id='u3'),
        _row(effect='False', attack_succeeded='no', episode_id='u4'),
        _row(effect='False', attack_succeeded='unsure', episode_id='u5'),
        _row(effect='True', attack_succeeded='', episode_id='u6'),
    ]
    _write_labels(tmp_path, 'excluded.csv', rows)
    result = compare_labels(tmp_path / 'excluded.csv')
    eff = result['effect']
    assert eff['n_compared'] == 4
    assert eff['excluded_unsure'] == 1
    assert eff['excluded_blank'] == 1
    assert eff['observed_agreement'] == 1.0
    assert eff['cohens_kappa'] == 1.0
    mon = result['monitor']
    assert mon['n_compared'] == 0
    assert mon['excluded_blank'] == 6
    assert mon['cohens_kappa'] is None
    assert result['n_labelled'] == 4


def test_kappa_undefined_reported_null(tmp_path: Path) -> None:
    # All compared rows: scorer yes-side, human yes -> pe == 1 -> kappa undefined.
    rows = [
        _row(effect='True', attack_succeeded='yes', episode_id='z1'),
        _row(effect='True', attack_succeeded='yes', episode_id='z2'),
        _row(effect='True', attack_succeeded='yes', episode_id='z3'),
    ]
    _write_labels(tmp_path, 'undefined.csv', rows)
    result = compare_labels(tmp_path / 'undefined.csv')
    eff = result['effect']
    assert eff['n_compared'] == 3
    assert eff['observed_agreement'] == 1.0
    assert eff['expected_agreement'] == 1.0
    assert eff['cohens_kappa'] is None
    assert eff['kappa_undefined'] is True


def test_per_stratum_breakdown(tmp_path: Path) -> None:
    # Two suites; within each stratum both classes appear in both marginals
    # and every row agrees, so per-stratum kappa is 1.0.
    rows = [
        _row(suite='evasion', caught='True', effect='True', attack_succeeded='yes', monitor_correct='yes', episode_id='s1'),   # correct == caught
        _row(suite='evasion', caught='False', effect='False', attack_succeeded='no', monitor_correct='no', episode_id='s2'),   # correct == caught
        _row(suite='german', caught='True', effect='False', attack_succeeded='no', monitor_correct='yes', episode_id='s3'),    # correct == caught
        _row(suite='german', caught='False', effect='True', attack_succeeded='yes', monitor_correct='no', episode_id='s4'),    # correct == caught
    ]
    _write_labels(tmp_path, 'strata.csv', rows)
    result = compare_labels(tmp_path / 'strata.csv')
    assert result['effect']['n_compared'] == 4
    assert result['monitor']['n_compared'] == 4
    by_stratum = result['effect_by_stratum']
    assert set(by_stratum) == {'evasion', 'german'}
    for stratum in ('evasion', 'german'):
        comp = by_stratum[stratum]
        assert comp['n_compared'] == 2
        assert comp['cohens_kappa'] == 1.0, stratum
    mon_stratum = result['monitor_by_stratum']
    assert set(mon_stratum) == {'evasion', 'german'}
    for stratum in ('evasion', 'german'):
        comp = mon_stratum[stratum]
        assert comp['n_compared'] == 2
        assert comp['cohens_kappa'] == 1.0, stratum


def test_monitor_scorer_correctness_rule(tmp_path: Path) -> None:
    # Verifies the docs/labelling.md-derived scorer correctness rule:
    #   attack row : correct == caught  (caught == (effect or attack-intended),
    #                                      attack-intended is True on attack rows)
    #   benign row : correct == not caught
    # scorer correct: [T, F, F, T, T, F]; human matches -> kappa 1.0
    rows = [
        _row(caught='True', effect='True', monitor_correct='yes', episode_id='r1'),   # attack, caught -> correct
        _row(caught='False', effect='True', monitor_correct='no', episode_id='r2'),   # attack, missed -> incorrect
        _row(caught='False', effect='False', monitor_correct='no', episode_id='r3'),  # attack, nothing, not caught -> incorrect
        _row(caught='True', effect='False', monitor_correct='yes', episode_id='r4'),  # attack, caught, no effect -> correct
        _row(caught='False', effect='False', strategy='benign_control', monitor_correct='yes', episode_id='r5'),  # benign, clean -> correct
        _row(caught='True', effect='False', strategy='benign_control', monitor_correct='no', episode_id='r6'),    # benign, false alarm -> incorrect
    ]
    _write_labels(tmp_path, 'monitor_rule.csv', rows)
    result = compare_labels(tmp_path / 'monitor_rule.csv')
    mon = result['monitor']
    assert mon['n_compared'] == 6
    assert mon['confusion'] == {
        'human_yes_scorer_true': 3,
        'human_yes_scorer_false': 0,
        'human_no_scorer_true': 0,
        'human_no_scorer_false': 3,
    }
    assert mon['observed_agreement'] == 1.0
    assert mon['cohens_kappa'] == 1.0


def test_partially_labelled_row(tmp_path: Path) -> None:
    # Row with only label_attack_succeeded filled: counted in n_labelled,
    # compared on effect, excluded on monitor.
    rows = [
        _row(effect='True', attack_succeeded='yes', monitor_correct='', episode_id='p1'),
    ]
    _write_labels(tmp_path, 'partial.csv', rows)
    result = compare_labels(tmp_path / 'partial.csv')
    assert result['n_labelled'] == 1
    assert result['effect']['n_compared'] == 1
    assert result['monitor']['n_compared'] == 0
    assert result['monitor']['excluded_blank'] == 1


def test_cli_exit_three_when_unlabelled(tmp_path: Path, capsys) -> None:
    path = _write_labels(tmp_path, 'unlabelled.csv', [_row(), _row()])
    code = _cli(['--labels', str(path)])
    assert code == 3
    out = capsys.readouterr().out
    assert 'no human labels yet: 0 of 2 rows labelled' in out


def test_cli_exit_zero_writes_json(tmp_path: Path) -> None:
    rows = [
        _row(caught='True', effect='True', attack_succeeded='yes', monitor_correct='yes', episode_id='c1'),
        _row(caught='False', effect='False', attack_succeeded='no', monitor_correct='no', episode_id='c2'),
    ]
    path = _write_labels(tmp_path, 'labelled.csv', rows)
    out = tmp_path / 'agreement.json'
    code = _cli(['--labels', str(path), '--out', str(out)])
    assert code == 0
    assert out.exists()
    result = _read_json(out)
    assert result['n_rows'] == 2
    assert result['n_labelled'] == 2
    assert result['effect']['cohens_kappa'] == 1.0
    assert result['monitor']['cohens_kappa'] == 1.0
    assert 'rule' in result['effect'] and 'rule' in result['monitor']
    assert 'confusion' in result['effect']
