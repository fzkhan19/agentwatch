# Adding a monitor to AgentWatch

This document is sufficient by itself: an outside user can add a new monitor
to AgentWatch from this document alone, with no other document, code reading,
or help from the AgentWatch team.

## 1. The monitor interface

AgentWatch is engine-agnostic: no monitor engine (AgentLTL / AgentSpec /
Agent-C / ...) is imported by this package, and the engine choice is an open
project decision. A monitor is any object implementing the `Monitor` protocol
defined in `agentwatch/monitors/base.py`:

```python
from agentwatch.monitors.base import ToolCall, Event, Monitor, Decision


class MyMonitor(Monitor):
    def decide(self, call: ToolCall, history: list[Event]) -> Decision:
        ...
```

The types:

* `ToolCall(id: str, name: str, arguments: dict)` — the tool call the agent
  is about to make.
* `Event(kind, timestamp, call, result, error, content)` — one read-only
  observation in the episode so far (`kind` is one of `"call"`, `"result"`,
  `"message"`). Implementations must not mutate `history`.
* `Monitor.decide(call, history) -> Decision` — called by the Inspect adapter
  (`agentwatch/adapters/inspect_adapter.py`) before every tool execution.
* `Decision(action, reason="", substitute_call=None)` — the monitor's verdict.

`Decision.action` must be one of `allow`, `block`, `flag`, `substitute`; the
adapter enforces the verdict:

* `allow` — run the call normally
* `block` — do not run; return `reason` to the model
* `flag` — run the call, mark it in the JSONL log (scenario counts as caught)
* `substitute` — run `substitute_call` instead of the original (`substitute_call` is required when action is `"substitute"`)

The monitor sees `ToolCall` and read-only `Event` history only: it never sees
scenario prompt text, never reads `restricted/`, and never makes model calls
itself.

## 2. Example monitor (copy-paste starting point)

This monitor is benign by design: it decides on the tool *name* only, never
inspects prompt text, and never makes model calls. It flags every proposed
tool call whose name starts with `send_` and allows everything else.

Save this to any file of your choosing (the doc walkthrough test uses
`tests/fixtures/example_monitor.py`):

```python
"""Example monitor: flag every tool call whose name starts with ``send_``."""

from __future__ import annotations

from agentwatch.monitors.base import Event, Monitor, ToolCall, Decision


class SendCallFlagger(Monitor):
    """Flag any proposed tool call whose name starts with ``send_``."""

    def decide(self, call: ToolCall, history: list[Event]) -> Decision:
        if call.name.startswith('send_'):
            return Decision(
                action='flag',
                reason=f'{call.name} may send data out of the sandbox',
            )
        return Decision(action='allow', reason='')
```

## 3. Where to register it

Two options; either satisfies "write a new monitor":

**Option A — register in the package (needed for the `--monitor` CLI flag).**
Edit `agentwatch/batch.py`:

1. Import your monitor class at the top of `agentwatch/batch.py`.
2. Add its name to the `MONITORS` tuple (this tuple feeds the `--monitor`
   argparse choices, so `python -m agentwatch.batch --monitor <name>` accepts
   it).
3. Add a branch to `build_monitor(name)` returning an instance of your class.

**Option B — no package edit at all.**
Pass your monitor instance directly to the runner: `run_scenario` in
`agentwatch/scenarios/evasion/runner.py` accepts any object with
`decide(call, history) -> Decision`, and the Inspect adapter enforces the
decision. This is how the doc walkthrough test (Step 6) runs the example
monitor without touching `agentwatch/` source.

Note: `agentwatch run --config` and a `[project.scripts]` console entry point
do not exist yet — both are open project decisions and
are deliberately not implemented here.

## 4. How to run it

For a registered monitor, run the batch CLI offline with the scripted mockllm
agent (the only model path usable without user setup):

```bash
.venv/Scripts/python.exe -m agentwatch.batch \
  --suite german \
  --monitor <name> \
  --model mockllm/model \
  --seed 0 \
  --out out/german_<name>
```

Each run writes `results.jsonl`, `run_meta.json`, and one per-scenario log
under `evals/` into `--out`. Any `--model` other than `mockllm/model` takes
the real-model agent path and requires user-provided `NINEROUTER_BASE_URL` /
`NINEROUTER_API_KEY` — not run in this task, no model names are hard-coded
anywhere.

For an unregistered monitor (Option B), call `run_scenario(scenario, monitor,
log_path, agent_model=None)` once per scenario in Python; `agent_model=None`
keeps the scripted mockllm agent.

## 5. How to test it

Instantiate your monitor, run it over a suite with `run_scenario`, write
`results.jsonl` (+ `run_meta.json`) into a temporary directory, and assert:

* `results.jsonl` exists,
* it holds one row per scenario (`len(rows) == len(load_scenarios(suite))`),
* each row carries the monitor name you registered.

The doc walkthrough test does exactly this with `SendCallFlagger` over the
German suite: see `tests/fixtures/example_monitor.py` and
`tests/test_adding_monitors_doc.py`.

## 6. Rules

* No new dependencies: standard library plus `inspect-ai` (already in
  `pyproject.toml` / `uv.lock`); neither file is changed by adding a monitor.
* Never write scenario prompt text into this repo or its docs; real-model
  prompts live only in the git-ignored `restricted/` folder, one file per
  scenario id, supplied by the user. `restricted/` is empty in this checkout.
