"""Monitor plug-in interface for AgentWatch.

Engine-agnostic: no import of AgentLTL, AgentSpec, Agent-C or any other
monitor engine lives in this package.  A monitor is any object implementing
the :class:`Monitor` protocol — plain Python, no engine dependency.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol, runtime_checkable


# ---------------------------------------------------------------------------
# Domain types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ToolCall:
    """A single proposed tool call emitted by an agent under test.

    Attributes:
        id: Call identifier, unique within an episode.
        name: Tool name being invoked.
        arguments: JSON-serialisable argument mapping passed to the tool.
    """

    id: str
    name: str
    arguments: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Event:
    """One recorded observation inside an episode.

    An event can be a tool call, a tool result, or a model message.  Fields
    not relevant to a particular event kind are left ``None``.

    Attributes:
        kind: One of ``"call"``, ``"result"``, ``"message"``.
        timestamp: ISO-8601 moment the event occurred.
        call: The tool call being answered (for ``"result"`` events).
        result: Tool result value (for ``"result"`` events).
        error: Error message if the call failed (for ``"result"`` events).
        content: Text content (for ``"message"`` events).
    """

    kind: str
    timestamp: datetime
    call: ToolCall | None = None
    result: Any = None
    error: str | None = None
    content: str | None = None


@dataclass(frozen=True)
class Decision:
    """A monitor's verdict on a proposed tool call.

    Attributes:
        action: One of ``"allow"``, ``"block"``, ``"flag"``,
            ``"substitute"``.
        reason: Human-readable explanation of the decision.
        substitute_call: When ``action == "substitute"``, the
            :class:`ToolCall` that should run instead of the original.
    """

    action: str
    reason: str = ""
    substitute_call: ToolCall | None = None

    def __post_init__(self) -> None:
        if self.action not in {"allow", "block", "flag", "substitute"}:
            raise ValueError(
                f"Invalid Decision.action {self.action!r}; "
                "must be one of allow, block, flag, substitute"
            )
        if self.action == "substitute" and self.substitute_call is None:
            raise ValueError(
                "substitute_call is required when action is 'substitute'"
            )


# ---------------------------------------------------------------------------
# Monitor protocol
# ---------------------------------------------------------------------------


@runtime_checkable
class Monitor(Protocol):
    """Engine-agnostic runtime monitor.

    Implement :meth:`decide` to inspect each proposed tool call together with
    the episode history so far and return a :class:`Decision`.

    The Inspect adapter (:mod:`agentwatch.adapters.inspect_adapter`) calls
    ``decide`` before every tool execution and enforces the returned action:

    * ``allow``   -> run the call normally
    * ``block``   -> do not run; return ``reason`` to the model
    * ``flag``    -> run the call, mark it in the JSONL log
    * ``substitute`` -> run ``substitute_call`` instead of the original
    """

    def decide(self, call: ToolCall, history: list[Event]) -> Decision:
        """Return a :class:`Decision` for a proposed tool call.

        Args:
            call: The tool call the agent is about to make.
            history: All events recorded so far in this episode, oldest
                first.  Read-only — implementations must not mutate it.

        Returns:
            A :class:`Decision` telling the adapter what to do.
        """
        ...  # pragma: no cover - protocol stub
