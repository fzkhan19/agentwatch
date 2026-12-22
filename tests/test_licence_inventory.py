import csv
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "licence_inventory.py"
REPO_ROOT = Path(__file__).resolve().parent.parent
UNKNOWN_TEXT = "UNKNOWN (no metadata)"
FIELDNAMES = ['Name', 'Version', 'License', 'License-Expression', 'Trove-Classifiers']


def run_script(out_path):
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(out_path)],
        cwd=REPO_ROOT,
        capture_output=True, text=True,
    )


def test_licence_inventory_writes_csv(tmp_path):
    out_path = tmp_path / "licence-inventory.csv"
    result = run_script(out_path)
    assert result.returncode == 0, result.stderr
    assert out_path.is_file()
    rows = list(csv.DictReader(out_path.open(encoding="utf-8", newline="")))
    assert len(rows) > 0
    assert f"Wrote {len(rows)} rows to {out_path}" in result.stdout


def test_licence_inventory_unknown_rows_text(tmp_path):
    out_path = tmp_path / "licence-inventory.csv"
    result = run_script(out_path)
    assert result.returncode == 0, result.stderr
    rows = list(csv.DictReader(out_path.open(encoding="utf-8", newline="")))
    assert len(rows) > 0
    assert list(rows[0].keys()) == FIELDNAMES
    unknown_rows = [row for row in rows if UNKNOWN_TEXT in row.values()]
    assert len(unknown_rows) >= 1
    assert f"UNKNOWN rows: {len(unknown_rows)}" in result.stdout
