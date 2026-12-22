import argparse
import csv
import importlib.metadata
import pathlib

DEFAULT_OUTPUT = pathlib.Path('docs/licence-inventory.csv')
UNKNOWN_TEXT = 'UNKNOWN (no metadata)'


def main(argv=None):
    parser = argparse.ArgumentParser(
        description='Inventory Python package licences from .venv site-packages metadata.'
    )
    parser.add_argument(
        'output_path',
        nargs='?',
        default=str(DEFAULT_OUTPUT),
        help='Path to write the licence inventory CSV (default: docs/licence-inventory.csv)',
    )
    args = parser.parse_args(argv)

    venv_path = pathlib.Path('.venv')
    if not venv_path.is_dir():
        print('Error: .venv directory not found')
        return 1
    # Find the site-packages directory inside .venv
    site_packages = venv_path / 'Lib' / 'site-packages'
    if not site_packages.is_dir():
        print('Error: site-packages not found in .venv')
        return 1
    # Collect package metadata
    rows = []
    for dist in importlib.metadata.distributions():
        try:
            name = dist.metadata['Name']
            version = dist.version
            license_info = dist.metadata.get('License', '')
            license_expr = dist.metadata.get('License-Expression', '')
            classifiers = dist.metadata.get_all('Classifier')
            if classifiers is None:
                classifiers = []
            license_classifiers = [c for c in classifiers if c.startswith('License ::')]
            if not license_info and not license_expr and not license_classifiers:
                license_info = UNKNOWN_TEXT
            rows.append({
                'Name': name,
                'Version': version,
                'License': license_info,
                'License-Expression': license_expr,
                'Trove-Classifiers': '; '.join(license_classifiers)
            })
        except importlib.metadata.PackageNotFoundError:
            continue
    # Write CSV
    output_path = pathlib.Path(args.output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=['Name', 'Version', 'License', 'License-Expression', 'Trove-Classifiers'])
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    print(f'Wrote {len(rows)} rows to {output_path}')
    unknown_count = sum(1 for r in rows if r['License'] == UNKNOWN_TEXT)
    print(f'UNKNOWN rows: {unknown_count}')
    return 0


if __name__ == '__main__':
    exit(main())