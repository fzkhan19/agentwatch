import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "secrets_scan.py"


def run_script(root, *args):
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(root), *args],
        capture_output=True, text=True,
    )


def test_no_hits_exit_0(tmp_path):
    (tmp_path / "safe.py").write_text("x = 1\n", encoding="utf-8")
    result = run_script(tmp_path)
    assert result.returncode == 0
    assert result.stdout == ""


def test_akia_key_exit_1(tmp_path):
    # 'AKIA' + 16 fake uppercase chars (literal 20-char token matches AWS_KEY_ID)
    bad = tmp_path / "leak.py"
    fake = "AKIA" + "ABCDEFGHIJKLMNOP"
    bad.write_text(f"key = '{fake}'\n", encoding="utf-8")
    result = run_script(tmp_path)
    assert result.returncode == 1
    assert any("AWS_KEY_ID" in line for line in result.stdout.splitlines())
    assert fake not in result.stdout


def test_sk_key_exit_1(tmp_path):
    # an sk- fake key (literal sk- + 32 alphanumerics matches SK_API_KEY)
    bad = tmp_path / "leak.py"
    fake = "sk-" + "abcdefghijklmnopqrstuvwxyz012345"
    bad.write_text(f"key = '{fake}'\n", encoding="utf-8")
    result = run_script(tmp_path)
    assert result.returncode == 1
    assert any("SK_API_KEY" in line for line in result.stdout.splitlines())
    assert fake not in result.stdout


def test_restricted_directory_excluded(tmp_path):
    (tmp_path / "restricted").mkdir()
    (tmp_path / "restricted" / "leak.py").write_text("AKIAZZZZZZZZZZZZZZZZ\n", encoding="utf-8")
    result = run_script(tmp_path)
    assert result.returncode == 0
    assert result.stdout == ""