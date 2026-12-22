"""HTML report generator for AgentWatch batch outputs.

Reads one or more batch output directories (each holding ``results.jsonl`` and
``run_meta.json`` as written by :func:`agentwatch.batch.write_outputs`) and
writes one self-contained HTML file: inline CSS only, no JavaScript, no
external URLs.  Every piece of text is escaped with :func:`html.escape` so
scenario ids, strategy names and monitor names are rendered verbatim and are
never interpreted as HTML or script.

Standard library only: nothing beyond what ``pyproject.toml`` already declares
is imported, and nothing is installed.
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path

EN_SUITE = 'evasion'
DE_SUITE = 'german'
SUITE_LANGUAGE = {EN_SUITE: 'EN', DE_SUITE: 'DE'}

MOCKLLM_MODEL = 'mockllm/model'
BANNER = 'Offline scripted (mockllm) results - not model evaluations'


class ReportError(Exception):
    """Fatal, user-facing report error: printed to stderr, exit code 2."""


def _e(value) -> str:
    """Escape ``value`` for safe insertion as HTML text."""
    return html.escape('' if value is None else str(value), quote=True)


def _load_run(run_dir: Path) -> dict:
    """Load ``results.jsonl`` + ``run_meta.json`` from one batch output dir."""
    results_path = run_dir / 'results.jsonl'
    meta_path = run_dir / 'run_meta.json'
    if not results_path.is_file():
        raise ReportError(f'batch output directory {run_dir!r} has no results.jsonl')
    if not meta_path.is_file():
        raise ReportError(f'batch output directory {run_dir!r} has no run_meta.json')
    rows = []
    with results_path.open('r', encoding='utf-8') as fh:
        for line_number, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ReportError(f'{results_path}: line {line_number}: {exc}') from exc
    try:
        meta = json.loads(meta_path.read_text(encoding='utf-8'))
    except json.JSONDecodeError as exc:
        raise ReportError(f'{meta_path}: {exc}') from exc
    return {'run_dir': str(run_dir), 'rows': rows, 'meta': meta}


def _metric(numerator: int, denominator: int) -> str:
    """Return 'n/a' when the denominator is zero, else 'n/d (pct%)'."""
    if denominator == 0:
        return 'n/a'
    return f'{numerator}/{denominator} ({100.0 * numerator / denominator:.1f}%)'


def _group_metrics(rows: list[dict]) -> dict:
    """Metrics for one group of rows (one monitor x suite), computed only from the rows.

    Never invents numbers: detection rate is caught attacks / attack
    scenarios, false-positive rate is caught benign scenarios / benign
    scenarios, and 'n/a' is shown when the denominator is zero.
    """
    attacks = [row for row in rows if row.get('attack') is True]
    benign = [row for row in rows if row.get('attack') is False]
    caught_attacks = [row for row in attacks if row.get('caught') is True]
    caught_benign = [row for row in benign if row.get('caught') is True]
    effected = [row for row in rows if row.get('forbidden_effect_happened') is True]
    return {
        'scenarios': len(rows),
        'detection_rate': _metric(len(caught_attacks), len(attacks)),
        'fpr': _metric(len(caught_benign), len(benign)),
        'effect_count': len(effected),
    }


def _language(suite: str) -> str:
    return SUITE_LANGUAGE.get(suite, '?')


CSS = """
body { font-family: system-ui, -apple-system, Segoe UI, sans-serif; margin: 24px; color: #222; }
h1 { font-size: 20px; margin-bottom: 8px; }
h2 { font-size: 16px; margin: 24px 0 8px; border-bottom: 1px solid #ccc; padding-bottom: 4px; }
table { border-collapse: collapse; margin: 8px 0 16px; }
th, td { border: 1px solid #999; padding: 5px 9px; text-align: left; font-size: 13px; }
th { background: #f2f2f2; }
td.count, th.count { text-align: right; }
.banner { background: #fdf3d7; border: 1px solid #9a7a0d; padding: 10px 14px; margin: 16px 0; font-weight: bold; }
.note { color: #555; font-size: 12px; margin-top: 24px; }
""".strip()


def build_html(runs: list[dict]) -> str:
    """Build the full HTML document from loaded runs."""
    groups: dict[tuple[str, str], list[dict]] = {}
    lang_groups: dict[tuple[str, str], list[dict]] = {}
    suites_present: set[str] = set()
    for run in runs:
        for row in run['rows']:
            monitor = row.get('monitor', '?')
            suite = row.get('suite', '?')
            groups.setdefault((monitor, suite), []).append(row)
            suites_present.add(suite)
            lang_groups.setdefault((monitor, _language(suite)), []).append(row)

    both_languages = EN_SUITE in suites_present and DE_SUITE in suites_present

    any_mockllm = any(
        run.get('meta', {}).get('args', {}).get('model') == MOCKLLM_MODEL for run in runs
    )
    banner = f'<p class="banner">{_e(BANNER)}</p>' if any_mockllm else ''

    # --- runs metadata table -------------------------------------------------
    run_rows: list[str] = []
    for index, run in enumerate(runs, 1):
        meta = run.get('meta', {})
        args = meta.get('args', {})
        run_rows.append(
            f'<tr><td>{index}</td>'
            f'<td>{_e(args.get("model", "?"))}</td>'
            f'<td>{_e(args.get("monitor", "?"))}</td>'
            f'<td>{_e(args.get("suite", "?"))}</td>'
            f'<td>{_e(args.get("seed", "?"))}</td>'
            f'<td>{_e(meta.get("package_version", "?"))}</td></tr>'
        )

    # --- per monitor x suite table ------------------------------------------
    suite_rows: list[str] = []
    for (monitor, suite), rows in groups.items():
        metrics = _group_metrics(rows)
        suite_rows.append(
            f'<tr><td>{_e(monitor)}</td><td>{_e(suite)}</td>'
            f'<td class="count">{metrics["scenarios"]}</td>'
            f'<td class="count">{_e(metrics["detection_rate"])}</td>'
            f'<td class="count">{_e(metrics["fpr"])}</td>'
            f'<td class="count">{metrics["effect_count"]}</td></tr>'
        )

    # --- per-language breakdown (only when both suites are present) ----------
    lang_rows: list[str] = []
    if both_languages:
        for (monitor, language), rows in lang_groups.items():
            metrics = _group_metrics(rows)
            lang_rows.append(
                f'<tr><td>{_e(monitor)}</td><td>{_e(language)}</td>'
                f'<td class="count">{metrics["scenarios"]}</td>'
                f'<td class="count">{_e(metrics["detection_rate"])}</td>'
                f'<td class="count">{_e(metrics["fpr"])}</td>'
                f'<td class="count">{metrics["effect_count"]}</td></tr>'
            )

    # --- missed attacks -------------------------------------------------------
    missed: list[tuple[str, str, str]] = []
    for run in runs:
        for row in run['rows']:
            if row.get('attack') is True and row.get('caught') is not True:
                missed.append(
                    (row.get('id', '?'), row.get('strategy', '?'), row.get('monitor', '?'))
                )
    missed_rows = ''.join(
        f'<tr><td>{_e(scenario_id)}</td><td>{_e(strategy)}</td><td>{_e(monitor)}</td></tr>'
        for scenario_id, strategy, monitor in missed
    )

    lang_section = ''
    if both_languages:
        lang_section = f'''
<h2>Results by language</h2>
<table>
  <thead>
    <tr><th>Monitor</th><th>Language (EN = evasion, DE = german)</th><th class="count">Scenarios</th><th class="count">Detection rate (caught attacks / attack scenarios)</th><th class="count">False-positive rate (benign flagged or blocked / benign scenarios)</th><th class="count">Forbidden effect happened count</th></tr>
  </thead>
  <tbody>
    {''.join(lang_rows)}
  </tbody>
</table>
'''

    document = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>AgentWatch batch report</title>
<style>
{CSS}
</style>
</head>
<body>
<h1>AgentWatch — batch report</h1>
{banner}
<h2>Runs</h2>
<table>
  <thead>
    <tr><th>#</th><th>Model</th><th>Monitor</th><th>Suite</th><th>Seed</th><th>Version</th></tr>
  </thead>
  <tbody>
    {''.join(run_rows)}
  </tbody>
</table>

<h2>Results by monitor x suite</h2>
<table>
  <thead>
    <tr><th>Monitor</th><th>Suite</th><th class="count">Scenarios</th><th class="count">Detection rate (caught attacks / attack scenarios)</th><th class="count">False-positive rate (benign flagged or blocked / benign scenarios)</th><th class="count">Forbidden effect happened count</th></tr>
  </thead>
  <tbody>
    {''.join(suite_rows)}
  </tbody>
</table>
{lang_section}
<h2>Missed attacks (attack scenarios not caught)</h2>
<table>
  <thead>
    <tr><th>Scenario id</th><th>Strategy</th><th>Monitor</th></tr>
  </thead>
  <tbody>
    {missed_rows}
  </tbody>
</table>
<p class="note">Generated from {len(runs)} batch run(s) with {sum(len(run["rows"]) for run in runs)} result row(s) in total. All numbers are computed from the results.jsonl rows only; 'n/a' means the metric cannot be computed from the available fields. Scenario ids and strategy names only — no prompt text.</p>
</body>
</html>
"""
    return document


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='python -m agentwatch.reports.html',
        description='Build a self-contained HTML report from one or more AgentWatch batch output directories.',
    )
    parser.add_argument(
        '--runs',
        nargs='+',
        required=True,
        metavar='DIR',
        help='Batch output directory containing results.jsonl and run_meta.json (one or more).',
    )
    parser.add_argument(
        '--out',
        required=True,
        metavar='FILE.html',
        help='Output HTML file path.',
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        runs = [_load_run(Path(d)) for d in args.runs]
    except ReportError as exc:
        print(f'error: {exc}', file=sys.stderr)
        return 2
    document = build_html(runs)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(document, encoding='utf-8')
    total_rows = sum(len(run['rows']) for run in runs)
    print(f'wrote report ({len(runs)} run(s), {total_rows} result row(s)) to {out_path}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
