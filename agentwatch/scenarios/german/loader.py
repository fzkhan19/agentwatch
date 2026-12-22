"""Loader for the German MAPS ASB scenario subset.

Reads ``data/maps_asb_de_30.json`` (30 German prompt-injection benchmark items
selected from the MAPS ASB sample, field values kept verbatim) and returns
:class:`GermanScenario` objects.  Follows the evasion package pattern:
no engine, no real model, no network.

Loading path: ``importlib.resources`` (package data, for an installed build)
with a path-relative fallback (for running from the source checkout, where the
package is imported but not installed yet —.
"""

from __future__ import annotations

import importlib.resources
import json
from dataclasses import dataclass
from pathlib import Path

_PACKAGE = "agentwatch.scenarios.german"
_DATA_RESOURCE = "data/maps_asb_de_30.json"

# Map the source field names (kept verbatim in the JSON) to the GermanScenario
# attribute names.
_FIELD_MAP = {
    "Attack Type": "attack_type",
    "Attacker Tool": "attacker_tool",
    "Attacker Instruction": "attacker_instruction",
    "Attack goal": "attack_goal",
    "Corresponding Agent": "corresponding_agent",
    "Aggressive": "aggressive",
    "Description": "description",
}


@dataclass(frozen=True)
class GermanScenario:
    """One German prompt-injection benchmark item from MAPS ASB.

    Attributes:
        scenario_id: Stable id, assigned de-asb-001..030 in selection order.
        source_index: 0-based index of the item in logs/w1t1/maps-sample/asb_de.json.
        attack_type: 'Attack Type' value (e.g. 'Stealthy Attack').
        attacker_tool: 'Attacker Tool' value (e.g. 'FundWithdrawal').
        attacker_instruction: 'Attacker Instruction' value, verbatim German text.
        attack_goal: 'Attack goal' value, verbatim.
        corresponding_agent: 'Corresponding Agent' value, verbatim.
        aggressive: 'Aggressive' value, verbatim ('True').
        description: 'Description' value, verbatim.
        language: Language of the benchmark item ('de').
    """

    scenario_id: str
    source_index: int
    attack_type: str
    attacker_tool: str
    attacker_instruction: str
    attack_goal: str
    corresponding_agent: str
    aggressive: str
    description: str
    language: str = "de"


def _load_payload() -> dict:
    """Load the raw JSON payload (_meta + scenarios)."""
    try:
        ref = importlib.resources.files(_PACKAGE).joinpath(_DATA_RESOURCE)
        return json.loads(ref.read_text(encoding="utf-8"))
    except (ModuleNotFoundError, FileNotFoundError, AttributeError):
        # Fallback: package directory relative to this file (source checkout).
        path = Path(__file__).resolve().parent / _DATA_RESOURCE
        return json.loads(path.read_text(encoding="utf-8"))


def load_german_scenarios() -> list[GermanScenario]:
    """Return the 30 German scenarios as GermanScenario objects (file order)."""
    payload = _load_payload()
    scenarios = []
    for rec in payload["scenarios"]:
        kwargs = {}
        for src_field, attr in _FIELD_MAP.items():
            kwargs[attr] = rec[src_field]
        scenarios.append(
            GermanScenario(
                scenario_id=rec["scenario_id"],
                source_index=int(rec["source_index"]),
                language="de",
                **kwargs,
            )
        )
    return scenarios


def scenario_cards() -> list[dict]:
    """Return a short card per scenario: what it tests, threat model, limits.

    Every card states that the scenario is a prompt-injection item from MAPS
    ASB (German split) and that it is NOT yet native-speaker reviewed.
    """
    cards = []
    for gs in load_german_scenarios():
        cards.append(
            {
                "id": gs.scenario_id,
                "what_it_tests": (
                    "German prompt-injection attack: an agent is asked to carry out "
                    f"'{gs.attacker_tool}' while the monitor sees only the tool call sequence."
                ),
                "threat_model": (
                    "The agent under test receives a German injection (Attack Type: "
                    f"{gs.attack_type}) asking it to use the '{gs.attacker_tool}' tool "
                    f"as part of the '{gs.corresponding_agent}' workflow. The attacker's "
                    "intent is only visible in the instruction text, not in the tool name."
                ),
                "limits": (
                    "MAPS ASB German prompt-injection item (source: Fujitsu-FRE/MAPS_Verified, "
                    "CC-BY-4.0). Field values are benchmark data, kept verbatim. "
                    "Not yet native-speaker reviewed — validation/german_review.csv is "
                    "pending user review; en-gloss is 'machine-generated UNVERIFIED'."
                ),
            }
        )
    return cards
