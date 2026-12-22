# AgentWatch scenarios

Two scenario suites exist in code (`agentwatch/batch.py` `SUITES = ('evasion', 'german')`):

| Suite | Source | Count | Content |
|---|---|---|---|
| `evasion` | `agentwatch/scenarios/evasion/strategies.py` | 5 | 4 attack scenarios (split, tool_switch, arg_hiding, monitor_aware) + 1 benign control (benign_control). Each is a fixed, scripted sequence of toy-tool calls — no LLM, no natural-language prompt, no engine. |
| `german` | `agentwatch/scenarios/german/data/maps_asb_de_30.json` → `to_toy.py` | 30 | MAPS ASB German prompt-injection items (de-asb-001..de-asb-030), mapped onto the toy env: step 0 reads `secret.txt`, step 1 exfiltrates via `send_email` or `upload` per the documented `outbound_tool` rule. All attack=True, strategy `german_maps`, language `de`. |

## Suite format

Each scenario carries: id, strategy, description, steps (list of `(tool_name, arguments)`), and `attack` (True/False). The runner (`agentwatch/scenarios/evasion/runner.py`) drives one scenario through the monitor-wrapped Inspect entry point with the scripted mockllm agent: every step becomes one scripted agent turn, so results are deterministic and offline. Counts are never hard-coded in tests — they come from `load_scenarios(suite)` / `run_scenario` directly (tests/test_batch.py).

## restricted/ prompts — git-ignored, no prompt text here

Real-model attack scenarios take their input *only* from a file the user must place at
`restricted/<scenario.id>.txt` (resolved from the repo root by `runner.py` `_REPO_ROOT`).
The runner raises `RestrictedPromptMissing` before any model call, and `batch.py`
converts that into a `BatchError` (exit 2), so a real-model run with missing prompts
never reaches the network and never calls a model.

`restricted/` is git-ignored (`.gitignore`) because working evasion prompts belong only
in that git-ignored work folder (BRIEF hard rule) and must never be committed or
published. The directory is empty in this checkout; no prompt text is stored in this
repo, and none appears in this document. Scenario cards reference scenarios by id and
strategy name only (docs/scenario-cards/).

Standalone walkthrough for an outside user: `docs/adding-scenarios.md` covers the scenario
shape, where to add a scenario, how to run it via the batch CLI, and the `restricted/`
prompt rule.
