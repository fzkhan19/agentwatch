"""German scenario package.

Engine-independent, LLM-free German scenarios: 30 prompt-injection items
from the MAPS ASB German sample, mapped onto the toy env.  No
formal monitor engine is wired in (project decision pending).
"""

from agentwatch.scenarios.german.loader import (
    GermanScenario,
    load_german_scenarios,
    scenario_cards,
)
from agentwatch.scenarios.german import to_toy

__all__ = [
    "GermanScenario",
    "load_german_scenarios",
    "scenario_cards",
    "to_toy",
]
