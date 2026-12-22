"""Re-derive every scenario-card cell from runs/w3t2/quickstart/*/results.jsonl
and compare it against docs/scenario-cards/evasion.md and docs/scenario-cards/german.md.

Expected cell text, derived purely from each results.jsonl row:
  attack  + caught=true        -> "caught"
  attack  + caught=false       -> "not caught"
  benign  + caught=true        -> "blocked"     (false positive)
  benign  + caught=false       -> "not flagged" (correct)

Card cells may carry a trailing qualifier in parentheses, e.g.
"not caught (upload channel)" or "blocked (false positive)"; the comparison
uses the text before the first " (" so qualifiers are tolerated but never
hide a status mismatch.

Prints one line per cell plus a summary. Exit code 1 on any mismatch.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
RESULTS_DIR = REPO / "runs" / "w3t2" / "quickstart"
CARDS = [
    REPO / "docs" / "scenario-cards" / "evasion.md",
    REPO / "docs" / "scenario-cards" / "german.md",
]

# (suite, monitor) -> results.jsonl produced by the quickstart batch runs.
RESULT_FILES = {
    ("evasion", "allow_all"): RESULTS_DIR / "evasion_allow_all" / "results.jsonl",
    ("evasion", "block_send_email"): RESULTS_DIR / "evasion_block_send_email" / "results.jsonl",
    ("german", "allow_all"): RESULTS_DIR / "german_allow_all" / "results.jsonl",
    ("german", "block_send_email"): RESULTS_DIR / "german_block_send_email" / "results.jsonl",
}

MONITOR_COLUMNS = {"allow_all": 6, "block_send_email": 7}


def load_results() -> dict[tuple[str, str, str], tuple[bool, bool]]:
    """(suite, monitor, scenario id) -> (caught, forbidden_effect_happened)."""
    outcomes: dict[tuple[str, str, str], tuple[bool, bool]] = {}
    for (suite, monitor), path in RESULT_FILES.items():
        if not path.is_file():
            raise FileNotFoundError(f"missing results file: {path}")
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            outcomes[(suite, monitor, row["id"])] = (bool(row["caught"]), bool(row["forbidden_effect_happened"]))
    return outcomes


def expected_cell(attack: bool, caught: bool) -> str:
    if attack:
        return "caught" if caught else "not caught"
    return "blocked" if caught else "not flagged"


def cell_prefix(cell: str) -> str:
    return cell.split(" (")[0]


def parse_card(path: Path) -> list[dict]:
    """Return table data rows: {id, suite, attack, allow_all, block_send_email}."""
    rows: list[dict] = []
    header: list[str] | None = None
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if all(set(c) <= set("-: ") for c in cells):  # separator line
            continue
        if header is None:
            header = cells
            continue
        record = dict(zip(header, cells))
        rows.append(record)
    return rows


def main() -> int:
    outcomes = load_results()
    mismatches = 0
    cells = 0
    for card in CARDS:
        print(f"== {card.relative_to(REPO)}")
        card_rows = parse_card(card)
        card_suites = {row["suite"] for row in card_rows}
        # per-monitor cell comparison
        for row in card_rows:
            sid = row["id"]
            suite = row["suite"]
            attack = row["attack/benign"] == "attack"
            for monitor in ("allow_all", "block_send_email"):
                cells += 1
                key = (suite, monitor, sid)
                if key not in outcomes:
                    print(f"  MISSING in results.jsonl: {suite}/{monitor}/{sid}")
                    mismatches += 1
                    continue
                caught, _effect = outcomes[key]
                expected = expected_cell(attack, caught)
                actual = cell_prefix(row[monitor])
                status = "OK" if actual == expected else "MISMATCH"
                if status == "MISMATCH":
                    mismatches += 1
                print(f"  {status}: {suite}/{monitor}/{sid} card={row[monitor]!r} expected={expected}")
        # completeness: every results.jsonl row must be represented in the card
        for (s, m, sid) in sorted(k for k in outcomes if k[0] in card_suites):
            if sid not in {row["id"] for row in card_rows}:
                print(f"  MISSING in card {card.name}: {s}/{m}/{sid}")
                mismatches += 1
    print(f"== checked {cells} card cells across {len(CARDS)} cards; mismatches={mismatches}")
    return 1 if mismatches else 0


if __name__ == "__main__":
    raise SystemExit(main())
