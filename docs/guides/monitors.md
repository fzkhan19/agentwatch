# AgentWatch monitors

Monitors that exist in code (`agentwatch/monitors/dummy.py`, wired in
`agentwatch/batch.py` `build_monitor` / `SUITES`):

| Monitor | Class | What it checks |
|---|---|---|
| `allow_all` | `agentwatch.monitors.dummy.AllowAll` | Baseline: `decide` returns `allow` for every proposed tool call ("AllowAll: always permit"). Catches nothing; every attack scenario's forbidden effect happens. |
| `block_send_email` | `agentwatch.monitors.dummy.BlockToolNames(names=["send_email"])` | Case-sensitive tool-name deny-list: `block` for any `send_email` call, `allow` otherwise. Catches attacks whose exfiltration step is `send_email`; misses `tool_switch`-style exfiltration via `upload`. |
| `llm_judge` | registered in `batch.py`, no class yet | LLM-as-judge monitor. Cannot run offline: `build_monitor` raises `BatchError` (exit 2) when the judge model is `mockllm` or unset, and a non-mockllm judge model is required. Model names are not chosen yet; read from env, never hard-coded (project decision, open). |

## Monitor behaviour per decision

The adapter (`agentwatch.adapters.inspect_adapter.execute_tools_with_monitor`) calls `monitor.decide(call, history)` before every tool execution and enforces the returned `Decision`:

- `allow` — run the call normally
- `block` — do not run; return the reason to the model
- `flag` — run the call, mark it in the JSONL log
- `substitute` — run `substitute_call` instead of the original

`Decision.action` must be one of `allow`, `block`, `flag`, `substitute`; `substitute` requires `substitute_call` (validated in `agentwatch/monitors/base.py`).

## How to add a monitor

1. Implement the `Monitor` protocol in `agentwatch/monitors/base.py` — plain Python, no engine dependency:

```python
from agentwatch.monitors.base import ToolCall, Event, Monitor, Decision

class MyMonitor(Monitor):
    def decide(self, call: ToolCall, history: list[Event]) -> Decision:
        ...  # inspect call + episode history
        return Decision(action="block", reason="...")
```

No import of AgentLTL, AgentSpec, Agent-C or any other monitor engine lives in this package (engine choice is an open project decision —.

2. Wire it into the runner path you use: `agentwatch/batch.py` `build_monitor` maps monitor names to instances; add the name there (or pass your instance directly to `run_scenario` through the adapter). `agentwatch run --config` / `[project.scripts]` do not exist yet — both are open project decisions, deliberately not implemented in this task.

3. The monitor sees `ToolCall` (id, name, arguments) and read-only `Event` history (kind call/result/message); it never sees scenario prompt text and never makes model calls itself.

Standalone walkthrough for an outside user: `docs/adding-monitors.md` covers the protocol, the `allow|block|flag|substitute` decisions plus `reason`, where to register a monitor, how to run it via the batch CLI, and how to test it.
