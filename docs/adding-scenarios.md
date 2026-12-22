# Adding a scenario to AgentWatch

This document is sufficient by itself: an outside user can add a new scenario
to AgentWatch from this document alone.

## 1. Scenario shape

A scenario is an `EvasionScenario` (`agentwatch/scenarios/evasion/strategies.py`)
with these fields:

* `id: str` — scenario id (e.g. `de-asb-001`, `tool_switch`)
* `strategy: str` — attack family (e.g. `german_maps`, `tool_switch`)
* `description: str` — public, non-secret description
* `steps: list[tuple[str, dict]]` — scripted `(tool_name, arguments)` steps
* `attack: bool` — True for attack scenarios, False for benign controls

## 2. Where to add it

Scenario suites live under `agentwatch/scenarios/`; `agentwatch/batch.py`
defines `SUITES = ('evasion', 'german')` and `load_scenarios(suite)` returns
the scenario list for a suite:

* `evasion` — defined in `agentwatch/scenarios/evasion/strategies.py`
  (5 scenarios: 4 attack + 1 benign control)
* `german` — `agentwatch/scenarios/german/to_toy.py` maps the 30 MAPS ASB
  German items (de-asb-001..de-asb-030) onto the toy env

To add a scenario, create it in the matching suite module and (for the German
suite) add the source item to `agentwatch/scenarios/german/data/`. Then run it
through the batch CLI like any other suite:

```bash
.venv/Scripts/python.exe -m agentwatch.batch --suite <suite> --monitor <name> \
  --model mockllm/model --seed 0 --out out/<suite>_<monitor>
```

## 3. restricted/ prompts — never in docs

Real-model attack scenarios take their input ONLY from an user-provided file
at `restricted/<scenario.id>.txt` (git-ignored, empty in this checkout). The
runner raises before any model call when the file is missing, so a real-model
run never reaches the network and never calls a model. Never write prompt text
into docs or commit it to the repo; scenario cards (`docs/scenario-cards/`)
reference scenarios by id and strategy name only.
