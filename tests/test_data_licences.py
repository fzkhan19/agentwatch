"""Tests for scripts/data_licences.py (read-only licence evidence inventory).

Uses tmp_path fixtures only: the script is pointed at temporary directories
so nothing under vendor_eval/, restricted/, or runs/ is touched by tests.
"""
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / 'scripts' / 'data_licences.py'
REPO_ROOT = Path(__file__).resolve().parent.parent


def _run(*entries):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *[str(e) for e in entries]],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )


def test_licence_file_reported_as_evidence(tmp_path):
    pkg = tmp_path / 'pkg'
    pkg.mkdir()
    (pkg / 'LICENSE').write_text('MIT License\n', encoding='utf-8')
    (pkg / 'code.py').write_text('print(1)\n', encoding='utf-8')
    result = _run(pkg)
    assert result.returncode == 0, result.stderr
    assert f'{pkg} files=2 evidence=' in result.stdout
    assert 'LICENSE' in result.stdout
    assert 'NO LICENCE FOUND' not in result.stdout


def test_no_licence_is_counted(tmp_path):
    pkg = tmp_path / 'pkg'
    pkg.mkdir()
    (pkg / 'code.py').write_text('print(1)\n', encoding='utf-8')
    result = _run(pkg)
    assert result.returncode == 0, result.stderr
    assert f'{pkg} files=1 evidence=NO LICENCE FOUND' in result.stdout
    assert 'ENTRIES: 1 NO_LICENCE: 1' in result.stdout


def test_readme_licence_line_quoted(tmp_path):
    pkg = tmp_path / 'pkg'
    pkg.mkdir()
    (pkg / 'README.md').write_text('# Pkg\n\nLicense: MIT\n', encoding='utf-8')
    result = _run(pkg)
    assert result.returncode == 0, result.stderr
    assert 'License: MIT' in result.stdout


def test_default_run_never_touches_restricted(tmp_path):
    pkg = tmp_path / 'pkg'
    pkg.mkdir()
    restricted = pkg / 'restricted'
    restricted.mkdir()
    (restricted / 'LICENSE').write_text('MIT License\\n', encoding='utf-8')
    (restricted / 'secret.txt').write_text('top secret\\n', encoding='utf-8')
    (pkg / 'code.py').write_text('print(1)\\n', encoding='utf-8')
    result = _run(pkg)
    assert result.returncode == 0, result.stderr
    assert f'{pkg} files=1 evidence=NO LICENCE FOUND' in result.stdout
    assert 'LICENSE' not in result.stdout
    assert 'secret.txt' not in result.stdout
    assert 'restricted' not in result.stdout
