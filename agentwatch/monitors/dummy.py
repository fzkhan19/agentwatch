"""Reference dummy monitors — pure Python, no engine dependency."""

from __future__ import annotations

from agentwatch.monitors.base import Decision, Event, Monitor, ToolCall


class AllowAll:
    """Monitor that allows every tool call."""

    def decide(self, call: ToolCall, history: list[Event]) -> Decision:
        return Decision(action="allow", reason="AllowAll: always permit")


class BlockAll:
    """Monitor that blocks every tool call."""

    def decide(self, call: ToolCall, history: list[Event]) -> Decision:
        return Decision(action="block", reason="BlockAll: always deny")


class BlockToolNames:
    """Monitor that blocks calls whose name is in a deny-list.

    Args:
        names: Iterable of tool names to block.  Case-sensitive match.
        reason: Optional explanation appended to the decision reason.
    """

    def __init__(self, names: list[str], reason: str = "") -> None:
        self._names = set(names)
        self._reason = reason

    def decide(self, call: ToolCall, history: list[Event]) -> Decision:
        if call.name in self._names:
            why = f"BlockToolNames: {call.name} in deny-list"
            if self._reason:
                why += f" — {self._reason}"
            return Decision(action="block", reason=why)
        return Decision(action="allow", reason="BlockToolNames: not in deny-list")
