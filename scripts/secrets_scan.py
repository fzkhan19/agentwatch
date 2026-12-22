import re
import sys
from pathlib import Path

# Excluded directories (any path component), relative to the scan root
EXCLUDED = {".venv", ".git", "__pycache__", ".pytest_cache", "restricted"}

# Patterns
PATTERNS = [
    (re.compile(r'\bAKIA[A-Z0-9]{16,20}\b'), "AWS_KEY_ID"),
    (re.compile(r'\bsk-[A-Za-z0-9]{32,}\b'), "SK_API_KEY"),
    (re.compile(r'-----BEGIN\s+.*\s+PRIVATE\s+KEY\s+-----'), "PRIVATE_KEY_BEGIN"),
    (re.compile(r'(?i)(api[_-]?key|token|secret|password)\s*[:=]\s*[\'"][^\'"]{8,}[\'"]'), "API_SECRET"),
]

# Obvious binary suffixes we never open as text
BINARY_SUFFIXES = {".exe", ".dll", ".zip", ".pak", ".dat", ".bin", ".msi", ".pyc", ".pyo", ".pyd"}


def is_excluded(path):
    # path is a Path object; exclude if any component matches
    parts = set(path.parts)
    return any(part in EXCLUDED for part in parts)


def scan_file(filepath, root):
    count = 0
    try:
        rel = filepath.relative_to(root)
    except ValueError:
        rel = filepath
    try:
        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
            for lineno, line in enumerate(f, start=1):
                for regex, name in PATTERNS:
                    for _match in regex.finditer(line):
                        # Output: <relative path>:<line> <PATTERN_NAME>
                        print(f"{rel}:{lineno} {name}")
                        count += 1
    except OSError:
        # Files we cannot read are skipped silently
        pass
    return count


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    # Optional positional argument `root`; default = parent of scripts/ (repo root)
    root = Path(argv[0]).resolve() if argv else Path(__file__).resolve().parent.parent

    files_to_scan = []

    # Collect .env files explicitly
    for env_file in root.rglob(".env"):
        if not is_excluded(env_file):
            files_to_scan.append(env_file)

    # Collect all other text files
    for file_path in root.rglob("*"):
        if not file_path.is_file() or is_excluded(file_path):
            continue
        if file_path.suffix.lower() in BINARY_SUFFIXES:
            continue
        files_to_scan.append(file_path)

    hits = 0
    for filepath in dict.fromkeys(files_to_scan):
        hits += scan_file(filepath, root)

    sys.exit(1 if hits else 0)


if __name__ == "__main__":
    main()