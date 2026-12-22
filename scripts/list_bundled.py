# List bundled project files: files only (no directories), real byte sizes,
# relative paths. Same directory exclusions as scripts/secrets_scan.py
# (.venv, .git, __pycache__, restricted) plus *.pyc. Stdlib only.
from pathlib import Path

EXCLUDED = {".venv", ".git", "__pycache__", "restricted"}

root = Path(__file__).resolve().parent.parent

for path in sorted(root.rglob("*")):
    if not path.is_file():
        continue
    rel = path.relative_to(root)
    if any(part in EXCLUDED for part in rel.parts):
        continue
    if path.suffix.lower() == ".pyc":
        continue
    print(f"{path.stat().st_size}\t{rel.as_posix()}")
