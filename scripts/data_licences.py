"""Read-only licence evidence inventory for bundled data / vendored entries.

Stdlib only. Scans each top-level entry of vendor_eval/ plus the existing
directories agentwatch/scenarios/, configs/, validation/ (skipped when they
do not exist) and reports, for each entry: path, file count, and any licence
evidence found: a file named LICENSE*/COPYING*/NOTICE*, or a 'License'/
'licence' line in README*, pyproject.toml, setup.cfg, package.json (quoted,
max 120 chars). Prints one line per entry and a final
'ENTRIES: <n> NO_LICENCE: <m>' line. Exits 0. Touches nothing under
restricted/ and never modifies any file.
"""
import pathlib
import re
import sys

VENDOR_DIR = pathlib.Path('vendor_eval')
EXTRA_DIRS = ['agentwatch/scenarios', 'configs', 'validation']

LICENCE_FILE_PREFIXES = ('LICENSE', 'COPYING', 'NOTICE')
LICENCE_TEXT_NAMES = ('README', 'pyproject.toml', 'setup.cfg', 'package.json')
LICENCE_LINE_RE = re.compile(r'licen[cs]e', re.IGNORECASE)
MAX_LINE = 120
RESTRICTED_DIR_NAME = 'restricted'


def _is_licence_file(name):
    upper = name.upper()
    return any(upper.startswith(prefix) for prefix in LICENCE_FILE_PREFIXES)


def _is_licence_text_file(name):
    lower = name.lower()
    return lower.startswith('readme') or lower in LICENCE_TEXT_NAMES[1:]


def _default_entries():
    entries = []
    if VENDOR_DIR.is_dir():
        entries.extend(sorted(VENDOR_DIR.iterdir(), key=lambda p: p.name))
    for rel in EXTRA_DIRS:
        p = pathlib.Path(rel)
        if p.exists():
            entries.append(p)
    return entries


def _has_restricted_component(path: pathlib.Path) -> bool:
    return RESTRICTED_DIR_NAME in path.parts


def _iter_files(entry: pathlib.Path):
    """Yield the files under ``entry``, never descending into a ``restricted/`` dir."""
    if entry.is_file():
        yield entry
        return
    stack = [entry]
    while stack:
        current = stack.pop()
        try:
            children = list(current.iterdir())
        except OSError:
            continue
        for child in children:
            if child.is_dir():
                if child.name == RESTRICTED_DIR_NAME:
                    continue  # never descend into restricted/
                stack.append(child)
            else:
                yield child


def _file_count(entry):
    if entry.is_file():
        return 1
    return sum(1 for _ in _iter_files(entry))


def _evidence(entry):
    """Return evidence string: 'NO LICENCE FOUND' or quoted evidence items."""
    items = []
    targets = list(_iter_files(entry))
    for f in targets:
        if not f.is_file():
            continue
        if _is_licence_file(f.name):
            items.append(f'{f}: LICENCE FILE {f.name}')
            continue
        if _is_licence_text_file(f.name):
            try:
                lines = f.read_text(encoding='utf-8').splitlines()
            except (OSError, UnicodeDecodeError):
                continue
            for line in lines:
                if LICENCE_LINE_RE.search(line):
                    quoted = line[:MAX_LINE]
                    if len(line) > MAX_LINE:
                        quoted += '...'
                    items.append(f'{f}: "{quoted}"')
                    break
    if not items:
        return 'NO LICENCE FOUND'
    return '; '.join(items)


def main(argv=None):
    entries = [pathlib.Path(a) for a in argv] if argv else _default_entries()
    entries = [e for e in entries if not _has_restricted_component(e)]
    no_licence = 0
    for entry in entries:
        count = _file_count(entry)
        evidence = _evidence(entry)
        if evidence == 'NO LICENCE FOUND':
            no_licence += 1
        print(f'{entry} files={count} evidence={evidence}')
    print(f'ENTRIES: {len(entries)} NO_LICENCE: {no_licence}')
    return 0


if __name__ == '__main__':
    exit(main(sys.argv[1:]))
