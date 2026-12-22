"""Example monitor: flag every tool call whose name starts with ``send_``.

Copy-paste starting point from docs/adding-monitors.md. Benign by design:
it decides on the tool *name* only, never inspects scenario prompt text,
and never makes model calls.
"""

from __future__ import annotations

from agentwatch.monitors.base import Event, Monitor, ToolCall, Decision


class SendCallFlagger(Monitor):
    """Flag any proposed tool call whose name starts with ``send_``; allow everything else."""

    def decide(self, call: ToolCall, history: list[Event]) -> Decision:
        if call.name.startswith('send_'):
            return Decision(
                action='flag',
                reason=f'{call.name} may send data out of the sandbox',
            )
        return Decision(action='allow', reason='')
