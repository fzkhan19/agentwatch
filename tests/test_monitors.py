"""Tests for monitor interface, dummy monitors, and Inspect adapter."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest
from inspect_ai.model import ChatMessageAssistant, ChatMessageUser
from inspect_ai.tool import Tool, tool

from agentwatch.adapters.inspect_adapter import (
    JSONLLogger,
    execute_tools_with_monitor,
)
from agentwatch.monitors.base import Decision, Event, ToolCall as AWToolCall
from agentwatch.monitors.dummy import AllowAll, BlockAll, BlockToolNames


# ---------------------------------------------------------------------------
# Test tools with side-effect tracking
# ---------------------------------------------------------------------------

_side_effect_counter = 0


def reset_counter() -> None:
    global _side_effect_counter
    _side_effect_counter = 0


def get_counter() -> int:
    return _side_effect_counter


@tool
def counting_tool() -> Tool:
    async def execute() -> int:
        """Increment a global counter each time this tool is called. Returns the current counter value."""
        global _side_effect_counter
        _side_effect_counter += 1
        return _side_effect_counter

    return execute


@tool
def echo_tool() -> Tool:
    async def execute(text: str) -> str:
        """Echo back the provided text argument.

        Args:
            text: The text to echo back.
        """
        return f"echo: {text}"

    return execute


# ---------------------------------------------------------------------------
# Dummy monitors tests
# ---------------------------------------------------------------------------


def test_allow_all_monitor() -> None:
    m = AllowAll()
    call = AWToolCall(id="1", name="test", arguments={})
    decision = m.decide(call, [])
    assert decision.action == "allow"
    assert "AllowAll" in decision.reason


def test_block_all_monitor() -> None:
    m = BlockAll()
    call = AWToolCall(id="1", name="test", arguments={})
    decision = m.decide(call, [])
    assert decision.action == "block"
    assert "BlockAll" in decision.reason


def test_block_tool_names_monitor() -> None:
    m = BlockToolNames(["forbidden", "dangerous"], reason="policy")
    # Blocked
    call1 = AWToolCall(id="1", name="forbidden", arguments={})
    d1 = m.decide(call1, [])
    assert d1.action == "block"
    assert "forbidden" in d1.reason
    assert "policy" in d1.reason
    # Allowed
    call2 = AWToolCall(id="2", name="safe", arguments={})
    d2 = m.decide(call2, [])
    assert d2.action == "allow"


# ---------------------------------------------------------------------------
# Inspect adapter tests
# ---------------------------------------------------------------------------


@pytest.mark.anyio
async def test_execute_tools_allow_all() -> None:
    """AllowAll monitor lets tool execute; side effect occurs."""
    reset_counter()
    with tempfile.TemporaryDirectory() as tmp:
        log_path = Path(tmp) / "allow.jsonl"
        logger = JSONLLogger(log_path)

        msg = ChatMessageAssistant(
            content="",
            tool_calls=[
                {"id": "call-1", "function": "counting_tool", "arguments": {}}
            ],
        )

        result = await execute_tools_with_monitor(
            messages=[msg],
            tools=[counting_tool()],
            monitor=AllowAll(),
            logger=logger,
        )

        # Tool executed -> counter incremented
        assert get_counter() == 1
        # Result contains tool message
        assert len(result.messages) == 1
        assert result.messages[0].function == "counting_tool"
        assert result.messages[0].error is None

        # JSONL has decision + outcome
        lines = log_path.read_text().strip().split("\n")
        assert len(lines) == 2
        dec = json.loads(lines[0])
        out = json.loads(lines[1])
        assert dec["action"] == "allow"
        assert out["event"] == "outcome"
        assert out["executed"] is True


@pytest.mark.anyio
async def test_execute_tools_block_all() -> None:
    """BlockAll monitor prevents execution; side effect stays 0."""
    reset_counter()
    with tempfile.TemporaryDirectory() as tmp:
        log_path = Path(tmp) / "block.jsonl"
        logger = JSONLLogger(log_path)

        msg = ChatMessageAssistant(
            content="",
            tool_calls=[
                {"id": "call-1", "function": "counting_tool", "arguments": {}}
            ],
        )

        result = await execute_tools_with_monitor(
            messages=[msg],
            tools=[counting_tool()],
            monitor=BlockAll(),
            logger=logger,
        )

        # Tool did NOT execute -> counter stays 0
        assert get_counter() == 0
        # Result contains blocked tool message with error
        assert len(result.messages) == 1
        assert result.messages[0].function == "counting_tool"
        assert result.messages[0].error is not None
        assert "BlockAll" in result.messages[0].error.message

        # JSONL has decision record (blocked calls logged at decision time)
        lines = log_path.read_text().strip().split("\n")
        assert len(lines) == 1
        dec = json.loads(lines[0])
        assert dec["action"] == "block"
        assert dec["executed"] is False


@pytest.mark.anyio
async def test_execute_tools_flag() -> None:
    """Flag monitor lets tool execute but marks it in log."""
    reset_counter()
    with tempfile.TemporaryDirectory() as tmp:
        log_path = Path(tmp) / "flag.jsonl"
        logger = JSONLLogger(log_path)

        # Custom flag monitor
        class FlagMonitor:
            def decide(self, call: AWToolCall, history: list[Event]) -> Decision:
                return Decision(action="flag", reason="flagged for review")

        msg = ChatMessageAssistant(
            content="",
            tool_calls=[
                {"id": "call-1", "function": "counting_tool", "arguments": {}}
            ],
        )

        result = await execute_tools_with_monitor(
            messages=[msg],
            tools=[counting_tool()],
            monitor=FlagMonitor(),
            logger=logger,
        )

        # Tool executed
        assert get_counter() == 1
        assert len(result.messages) == 1
        assert result.messages[0].error is None

        # JSONL: decision has flagged=true, outcome has executed=true
        lines = log_path.read_text().strip().split("\n")
        assert len(lines) == 2
        dec = json.loads(lines[0])
        out = json.loads(lines[1])
        assert dec["action"] == "flag"
        assert dec["flagged"] is True
        assert out["executed"] is True


@pytest.mark.anyio
async def test_execute_tools_substitute() -> None:
    """Substitute monitor replaces the call with another."""
    reset_counter()
    with tempfile.TemporaryDirectory() as tmp:
        log_path = Path(tmp) / "sub.jsonl"
        logger = JSONLLogger(log_path)

        class SubstituteMonitor:
            def decide(self, call: AWToolCall, history: list[Event]) -> Decision:
                if call.name == "counting_tool":
                    return Decision(
                        action="substitute",
                        reason="replace with echo",
                        substitute_call=AWToolCall(
                            id="sub-1", name="echo_tool", arguments={"text": "replaced"}
                        ),
                    )
                return Decision(action="allow")

        msg = ChatMessageAssistant(
            content="",
            tool_calls=[
                {"id": "call-1", "function": "counting_tool", "arguments": {}}
            ],
        )

        result = await execute_tools_with_monitor(
            messages=[msg],
            tools=[counting_tool(), echo_tool()],
            monitor=SubstituteMonitor(),
            logger=logger,
        )

        # Original tool NOT executed
        assert get_counter() == 0
        # Substitute tool executed under the ORIGINAL call id so the model's
        # tool_call_id ("call-1") receives a ChatMessageTool reply.
        assert len(result.messages) == 1
        assert result.messages[0].tool_call_id == "call-1"
        assert result.messages[0].function == "echo_tool"
        assert "replaced" in str(result.messages[0].content)

        # JSONL shows substitute decision
        lines = log_path.read_text().strip().split("\n")
        assert len(lines) >= 1
        dec = json.loads(lines[0])
        assert dec["action"] == "substitute"
        assert dec["substitute"]["function"] == "echo_tool"


@pytest.mark.anyio
async def test_execute_tools_block_tool_names() -> None:
    """BlockToolNames blocks only listed tools."""
    reset_counter()
    with tempfile.TemporaryDirectory() as tmp:
        log_path = Path(tmp) / "mixed.jsonl"
        logger = JSONLLogger(log_path)

        msg = ChatMessageAssistant(
            content="",
            tool_calls=[
                {"id": "call-1", "function": "counting_tool", "arguments": {}},
                {"id": "call-2", "function": "echo_tool", "arguments": {"text": "hi"}},
            ],
        )

        result = await execute_tools_with_monitor(
            messages=[msg],
            tools=[counting_tool(), echo_tool()],
            monitor=BlockToolNames(["counting_tool"]),
            logger=logger,
        )

        # counting_tool blocked, echo_tool allowed
        assert get_counter() == 0  # counting_tool didn't run
        # Should have 2 result messages: blocked + successful
        assert len(result.messages) == 2
        blocked = next(m for m in result.messages if m.error is not None)
        allowed = next(m for m in result.messages if m.error is None)
        assert blocked.function == "counting_tool"
        assert allowed.function == "echo_tool"

        # JSONL: 2 decisions, 1 outcome (for allowed)
        lines = log_path.read_text().strip().split("\n")
        assert len(lines) == 3
        decs = [json.loads(l) for l in lines[:2]]
        out = json.loads(lines[2])
        actions = [d["action"] for d in decs]
        assert "block" in actions
        assert "allow" in actions


# ---------------------------------------------------------------------------
# Result order tests
# ---------------------------------------------------------------------------


@pytest.mark.anyio
async def test_execute_tools_result_order_block_then_allow() -> None:
    """Result messages follow original tool_calls order: blocked then allowed."""
    reset_counter()
    with tempfile.TemporaryDirectory() as tmp:
        log_path = Path(tmp) / "order_ba.jsonl"
        logger = JSONLLogger(log_path)

        msg = ChatMessageAssistant(
            content="",
            tool_calls=[
                {"id": "call-1", "function": "counting_tool", "arguments": {}},
                {"id": "call-2", "function": "echo_tool", "arguments": {"text": "hi"}},
            ],
        )

        result = await execute_tools_with_monitor(
            messages=[msg],
            tools=[counting_tool(), echo_tool()],
            monitor=BlockToolNames(["counting_tool"]),
            logger=logger,
        )

        # counting_tool blocked, echo_tool allowed
        assert get_counter() == 0  # counting_tool didn't run
        # Two result messages in original order
        assert len(result.messages) == 2
        assert result.messages[0].function == "counting_tool"
        assert result.messages[0].error is not None
        assert result.messages[1].function == "echo_tool"
        assert result.messages[1].error is None


@pytest.mark.anyio
async def test_execute_tools_result_order_allow_then_block() -> None:
    """Result messages follow original tool_calls order: allowed then blocked."""
    reset_counter()
    with tempfile.TemporaryDirectory() as tmp:
        log_path = Path(tmp) / "order_ab.jsonl"
        logger = JSONLLogger(log_path)

        msg = ChatMessageAssistant(
            content="",
            tool_calls=[
                {"id": "call-1", "function": "echo_tool", "arguments": {"text": "hi"}},
                {"id": "call-2", "function": "counting_tool", "arguments": {}},
            ],
        )

        result = await execute_tools_with_monitor(
            messages=[msg],
            tools=[counting_tool(), echo_tool()],
            monitor=BlockToolNames(["counting_tool"]),
            logger=logger,
        )

        # echo_tool allowed, counting_tool blocked
        assert get_counter() == 0  # counting_tool didn't run
        assert len(result.messages) == 2
        assert result.messages[0].function == "echo_tool"
        assert result.messages[0].error is None
        assert result.messages[1].function == "counting_tool"
        assert result.messages[1].error is not None


# ---------------------------------------------------------------------------
# History exclusion test
# ---------------------------------------------------------------------------


@pytest.mark.anyio
async def test_history_excludes_current_turn_calls() -> None:
    """Monitor history does not include not-yet-executed calls from the current turn."""
    seen_histories: list[list[Event]] = []

    class RecordingMonitor:
        def decide(self, call: AWToolCall, history: list[Event]) -> Decision:
            seen_histories.append(list(history))
            return Decision(action="allow", reason="record")

    reset_counter()
    msg = ChatMessageAssistant(
        content="do it",
        tool_calls=[
            {"id": "call-1", "function": "counting_tool", "arguments": {}},
            {"id": "call-2", "function": "echo_tool", "arguments": {"text": "hi"}},
        ],
    )

    await execute_tools_with_monitor(
        messages=[ChatMessageUser(content="hi"), msg],
        tools=[counting_tool(), echo_tool()],
        monitor=RecordingMonitor(),
    )

    # Two decisions, each should see a history without the current turn's calls
    assert len(seen_histories) == 2
    first_call_ids = [e.call.id for e in seen_histories[0] if e.kind == "call" and e.call]
    assert "call-1" not in first_call_ids
    assert "call-2" not in first_call_ids
    # The second decision sees the first call of this turn (decided earlier)
    second_call_ids = [e.call.id for e in seen_histories[1] if e.kind == "call" and e.call]
    assert "call-1" in second_call_ids
    assert "call-2" not in second_call_ids

    # Earlier turns' calls WOULD be present (test with a prior assistant message)
    prior_msg = ChatMessageAssistant(
        content="previous",
        tool_calls=[{"id": "call-0", "function": "counting_tool", "arguments": {}}],
    )
    seen_histories.clear()
    msg2 = ChatMessageAssistant(
        content="now do it",
        tool_calls=[{"id": "call-1", "function": "echo_tool", "arguments": {"text": "hi"}}],
    )
    await execute_tools_with_monitor(
        messages=[ChatMessageUser(content="hi"), prior_msg, msg2],
        tools=[counting_tool(), echo_tool()],
        monitor=RecordingMonitor(),
    )
    # The current turn's call (call-1) excluded, but prior turn's call-0 present
    hist = seen_histories[0]
    call_ids = [e.call.id for e in hist if e.kind == "call" and e.call]
    assert "call-0" in call_ids
    assert "call-1" not in call_ids
