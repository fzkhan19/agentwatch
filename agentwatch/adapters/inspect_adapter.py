"""Inspect adapter — wrap tool execution with a Monitor.

Public Inspect API used:
- `inspect_ai.model.execute_tools` — the public entry point for executing tool
  calls in the last assistant message.  See
  https://inspect-ai.aisi.gov.uk/reference/model/inspect_ai.model.execute_tools.html
"""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from inspect_ai.model import ChatMessageAssistant, ChatMessageTool, ExecuteToolsResult, execute_tools
from inspect_ai.tool import Tool, ToolCall, ToolCallError, ToolDef, ToolSource

from agentwatch.monitors.base import Decision, Event, Monitor, ToolCall as AWToolCall


# ---------------------------------------------------------------------------
# Conversion helpers
# ---------------------------------------------------------------------------


def _inspect_to_aw_call(icall: ToolCall) -> AWToolCall:
    """Convert Inspect's ToolCall to AgentWatch ToolCall."""
    return AWToolCall(
        id=icall.id or str(uuid.uuid4()),
        name=icall.function,
        arguments=dict(icall.arguments),
    )


def _aw_to_inspect_call(acall: AWToolCall) -> ToolCall:
    """Convert AgentWatch ToolCall to Inspect ToolCall."""
    return ToolCall(
        id=acall.id,
        function=acall.name,
        arguments=acall.arguments,
    )


def _messages_to_history(messages: list[Any]) -> list[Event]:
    """Convert Inspect message list to AgentWatch Event history.

    The caller must pass only messages whose tool calls have already been
    executed: calls proposed by the last assistant message are not yet
    executed and must not appear in the history handed to the monitor.
    """
    history: list[Event] = []
    for msg in messages:
        if hasattr(msg, "tool_calls") and msg.tool_calls:
            for icall in msg.tool_calls:
                history.append(
                    Event(
                        kind="call",
                        timestamp=datetime.now(timezone.utc),
                        call=_inspect_to_aw_call(icall),
                    )
                )
        elif hasattr(msg, "function") and msg.function is not None:
            # ChatMessageTool
            history.append(
                Event(
                    kind="result",
                    timestamp=datetime.now(timezone.utc),
                    # We don't have the original call id here; create minimal
                    call=AWToolCall(id=msg.tool_call_id or "", name=msg.function),
                    result=msg.content,
                    error=msg.error.message if msg.error else None,
                )
            )
        elif hasattr(msg, "content") and msg.content:
            # Assistant/user message
            text = (
                msg.content if isinstance(msg.content, str)
                else " ".join(c.text for c in msg.content if hasattr(c, "text"))
            )
            if text:
                history.append(
                    Event(
                        kind="message",
                        timestamp=datetime.now(timezone.utc),
                        content=text,
                    )
                )
    return history


def _make_blocked_tool_message(
    original_call: ToolCall,
    reason: str,
) -> ChatMessageTool:
    """Create a ChatMessageTool representing a blocked call."""
    return ChatMessageTool(
        content=f"[BLOCKED] {reason}",
        tool_call_id=original_call.id,
        function=original_call.function,
        error=ToolCallError(type="permission", message=reason),
    )


# ---------------------------------------------------------------------------
# JSONL logging
# ---------------------------------------------------------------------------


class JSONLLogger:
    """Append-only JSONL log for monitor decisions and tool outcomes."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def log(self, record: dict[str, Any]) -> None:
        record.setdefault("timestamp", datetime.now(timezone.utc).isoformat())
        with self._path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------------------
# Monitor-wrapped execute_tools
# ---------------------------------------------------------------------------


async def execute_tools_with_monitor(
    messages: list[Any],
    tools: list[Tool | ToolDef | ToolSource] | ToolSource,
    monitor: Monitor,
    logger: JSONLLogger | None = None,
    max_output: int | None = None,
    approval: list[Any] | None = None,
    review: list[Any] | None = None,
) -> ExecuteToolsResult:
    """Execute Inspect tool calls with a Monitor intercepting each call.

    For each tool call in the last assistant message:
    1. Call ``monitor.decide(call, history)``.
    2. Apply the decision:
       - ``allow``    -> call runs normally
       - ``block``    -> call does not execute; model receives ``reason`` as error
       - ``flag``     -> call runs normally; marked in log
       - ``substitute`` -> ``substitute_call`` executes instead of original
    3. Log the call, decision, and outcome to JSONL (if logger provided).

    Args:
        messages: Conversation messages (Inspect format).
        tools: Available tools.
        monitor: Monitor instance implementing :class:`Monitor`.
        logger: Optional JSONLLogger for recording decisions.
        max_output, approval, review: Passed through to ``execute_tools``.

    Returns:
        ExecuteToolsResult with tool result messages and any model output.
    """
    # Build history from messages BEFORE the last assistant message: the calls
    # proposed in that message are not yet executed, so they must not appear
    # in the history handed to the monitor.  Calls decided earlier in this
    # turn are appended to history as they are decided, so later calls in the
    # same turn see earlier decisions.
    # Find the last assistant message with tool_calls
    last_assistant_idx = -1
    last_assistant_msg: ChatMessageAssistant | None = None
    for i in range(len(messages) - 1, -1, -1):
        msg = messages[i]
        if isinstance(msg, ChatMessageAssistant) and msg.tool_calls:
            last_assistant_idx = i
            last_assistant_msg = msg
            break

    history = _messages_to_history(messages[:last_assistant_idx])

    if last_assistant_msg is None:
        # No tool calls to execute — just call the original (returns unchanged)
        return await execute_tools(messages, tools, max_output, approval, review)

    # Decide for each call
    decisions: list[Decision] = []
    new_tool_calls: list[ToolCall] = []  # calls that will actually run
    blocked_results: list[ChatMessageTool] = []  # results for blocked calls
    call_decisions: list[tuple[ToolCall, Decision]] = []  # (call, decision) pairs

    for icall in last_assistant_msg.tool_calls:
        aw_call = _inspect_to_aw_call(icall)
        decision = monitor.decide(aw_call, history)
        # Calls decided earlier in this turn are part of the history for
        # later calls in the same turn.
        history.append(
            Event(
                kind="call",
                timestamp=datetime.now(timezone.utc),
                call=aw_call,
            )
        )
        decisions.append(decision)
        call_decisions.append((icall, decision))

        if decision.action == "allow" or decision.action == "flag":
            # Runs normally
            new_tool_calls.append(icall)
            flag = decision.action == "flag"
            if logger:
                logger.log(
                    {
                        "event": "decision",
                        "call_id": icall.id,
                        "function": icall.function,
                        "arguments": icall.arguments,
                        "action": decision.action,
                        "reason": decision.reason,
                        "flagged": flag,
                    }
                )

        elif decision.action == "block":
            # Does not execute; create tool result with error
            blocked_msg = _make_blocked_tool_message(icall, decision.reason)
            blocked_results.append(blocked_msg)
            if logger:
                logger.log(
                    {
                        "event": "decision",
                        "call_id": icall.id,
                        "function": icall.function,
                        "arguments": icall.arguments,
                        "action": "block",
                        "reason": decision.reason,
                        "executed": False,
                    }
                )

        elif decision.action == "substitute":
            # Replace with substitute_call, executed under the ORIGINAL call id
            # so the model receives a response keyed by its original tool_call_id.
            if decision.substitute_call is not None:
                sub_call = _aw_to_inspect_call(decision.substitute_call)
                sub_call.id = icall.id
                new_tool_calls.append(sub_call)
                if logger:
                    logger.log(
                        {
                            "event": "decision",
                            "call_id": icall.id,
                            "function": icall.function,
                            "arguments": icall.arguments,
                            "action": "substitute",
                            "reason": decision.reason,
                            "substitute": {
                                "id": sub_call.id,
                                "function": sub_call.function,
                                "arguments": sub_call.arguments,
                            },
                        }
                    )
            else:
                # Should not happen (Decision validates), but fall back to block
                blocked_msg = _make_blocked_tool_message(
                    icall, "substitute: missing substitute_call"
                )
                blocked_results.append(blocked_msg)

    # If we modified the tool calls, create a new message list with the changes
    if new_tool_calls != list(last_assistant_msg.tool_calls):
        new_messages = list(messages)
        new_messages[last_assistant_idx] = ChatMessageAssistant(
            id=last_assistant_msg.id,
            content=last_assistant_msg.content,
            source=last_assistant_msg.source,
            metadata=last_assistant_msg.metadata,
            tool_calls=new_tool_calls,
            model=last_assistant_msg.model,
        )
        messages = new_messages

    # Execute the (possibly modified) tool calls
    result = await execute_tools(messages, tools, max_output, approval, review)

    # Build a map of tool_call_id -> result message from executed calls
    result_by_id: dict[str, ChatMessageTool] = {}
    for msg in result.messages:
        if isinstance(msg, ChatMessageTool):
            result_by_id[msg.tool_call_id] = msg

    # Prepend blocked results to the map so every original call has an entry
    for bmsg in blocked_results:
        result_by_id[bmsg.tool_call_id] = bmsg

    # Return messages in the original tool_calls order
    all_messages = [
        result_by_id[icall.id]
        for icall in last_assistant_msg.tool_calls
        if icall.id in result_by_id
    ]

    # Log execution outcomes
    if logger:
        for icall, decision in call_decisions:
            if decision.action in {"allow", "flag"}:
                rmsg = result_by_id.get(icall.id)
                logger.log(
                    {
                        "event": "outcome",
                        "call_id": icall.id,
                        "function": icall.function,
                        "action": decision.action,
                        "executed": True,
                        "result": rmsg.content if rmsg else None,
                        "error": rmsg.error.message if rmsg and rmsg.error else None,
                    }
                )
            elif decision.action == "substitute":
                # Substitute executed under original id; look up by that id
                rmsg = result_by_id.get(icall.id)
                logger.log(
                    {
                        "event": "outcome",
                        "call_id": icall.id,
                        "function": icall.function,
                        "action": "substitute",
                        "substituted": True,
                        "result": rmsg.content if rmsg else None,
                        "error": rmsg.error.message if rmsg and rmsg.error else None,
                    }
                )
            # blocked calls already logged at decision time

    return ExecuteToolsResult(messages=all_messages, output=result.output)
