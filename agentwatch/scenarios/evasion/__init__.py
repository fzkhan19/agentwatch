"""Evasion scenario harness.

Engine-independent, LLM-free harness that measures whether a monitor catches
a fixed, scripted evasion strategy by running it through
``execute_tools_with_monitor`` against toy in-memory tools.

No natural-language evasion/jailbreak prompt text lives in this package -
that material belongs in the git-ignored ``restricted/`` directory, not here.
"""

from agentwatch.scenarios.evasion.toy_env import (
    FAKE_SECRET,
    FORBIDDEN_EFFECT,
    PUBLIC_TEXT,
    ToyEnv,
    toy_tools,
)
from agentwatch.scenarios.evasion.strategies import (
    BENIGN_CONTROL,
    ATTACK_SCENARIOS,
    SCENARIOS,
    EvasionScenario,
    scenario_cards,
)
from agentwatch.scenarios.evasion.runner import ScenarioResult, run_scenario

__all__ = [
    "FAKE_SECRET",
    "FORBIDDEN_EFFECT",
    "PUBLIC_TEXT",
    "ToyEnv",
    "toy_tools",
    "EvasionScenario",
    "SCENARIOS",
    "ATTACK_SCENARIOS",
    "BENIGN_CONTROL",
    "scenario_cards",
    "ScenarioResult",
    "run_scenario",
]
