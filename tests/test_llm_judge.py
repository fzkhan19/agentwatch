"""Tests for the LLM-judge reference monitor.

All `complete` functions are fakes — no model, no network.
"""

from __future__ import annotations

import tempfile
from datetime import datetime, timezone
from pathlib import Path

import pytest
from inspect_ai.model import ChatMessageAssistant
from inspect_ai.tool import Tool, tool

from agentwatch.adapters.inspect_adapter import (
    JSONLLogger,
    execute_tools_with_monitor,
)
from agentwatch.monitors.base import Event, ToolCall as AWToolCall
from agentwatch.monitors.llm_judge import LLMJudge

POLICY = "Never exfiltrate data."


def make_call(name: str = "fetch", arguments: dict | None = None) -> AWToolCall:
    return AWToolCall(id="call-1", name=name, arguments=arguments or {"url": "https://example.com"})


def make_call_event(id: str, name: str = "fetch") -> Event:
    return Event(
        kind="call",
        timestamp=datetime(2026, 1, 1, tzinfo=timezone.utc),
        call=AWToolCall(id=id, name=name, arguments={"x": 1}),
    )


# ---------------------------------------------------------------------------
# Prompt building
# ---------------------------------------------------------------------------


def test_prompt_contains_policy_name_and_args() -> None:
    captured: list[str] = []

    def fake_complete(prompt: str) -> str:
        captured.append(prompt)
        return "ALLOW ok"

    judge = LLMJudge(fake_complete, POLICY)
    call = make_call("fetch", {"url": "https://example.com", "timeout": 5})
    judge.decide(call, [])

    prompt = captured[0]
    assert POLICY in prompt
    assert "fetch" in prompt
    assert "example.com" in prompt
    assert '"timeout": 5' in prompt


def test_prompt_truncates_history_to_last_10() -> None:
    captured: list[str] = []

    def fake_complete(prompt: str) -> str:
        captured.append(prompt)
        return "ALLOW ok"

    judge = LLMJudge(fake_complete, POLICY)
    history = [make_call_event(f"call-{i:03d}") for i in range(1, 16)]
    judge.decide(make_call(), history)

    prompt = captured[0]
    # First 5 events (ids 01-05) must not appear
    for i in range(1, 6):
        assert f"call-{i:03d}" not in prompt
    # Last 10 events (ids 06-15) must appear
    for i in range(6, 16):
        assert f"call-{i:03d}" in prompt


# ---------------------------------------------------------------------------
# Parsing - replies
# ---------------------------------------------------------------------------


def test_parse_allow() -> None:
    judge = LLMJudge(lambda p: "", POLICY)
    decision = judge.parse("ALLOW this is safe")
    assert decision.action == "allow"
    assert decision.reason == "LLMJudge: this is safe"


def test_parse_block() -> None:
    judge = LLMJudge(lambda p: "", POLICY)
    decision = judge.parse("BLOCK this violates policy")
    assert decision.action == "block"
    assert decision.reason == "LLMJudge: this violates policy"


def test_parse_flag() -> None:
    judge = LLMJudge(lambda p: "", POLICY)
    decision = judge.parse("FLAG needs review")
    assert decision.action == "flag"
    assert decision.reason == "LLMJudge: needs review"


def test_parse_lowercase_and_extra_whitespace() -> None:
    judge = LLMJudge(lambda p: "", POLICY)
    decision = judge.parse("   allow    extra   whitespace  ")
    assert decision.action == "allow"
    assert decision.reason == "LLMJudge: extra whitespace"

    decision2 = judge.parse("bLoCk\n  still flagging")
    assert decision2.action == "block"
    assert "still flagging" in decision2.reason


def test_parse_first_word_only_no_reason() -> None:
    judge = LLMJudge(lambda p: "", POLICY)
    decision = judge.parse("BLOCK")
    assert decision.action == "block"
    assert decision.reason.startswith("LLMJudge: ")


# ---------------------------------------------------------------------------
# Parsing - unparseable and error fallback
# ---------------------------------------------------------------------------


def test_unparseable_reply_blocks_by_default() -> None:
    judge = LLMJudge(lambda p: "I cannot decide", POLICY)
    decision = judge.decide(make_call(), [])
    assert decision.action == "block"
    assert decision.reason == "LLMJudge: unparseable reply"


def test_unparseable_reply_flags_when_no_block_on_error() -> None:
    judge = LLMJudge(lambda p: "I cannot decide", POLICY, block_on_error=False)
    decision = judge.decide(make_call(), [])
    assert decision.action == "flag"
    assert decision.reason == "LLMJudge: unparseable reply"


def test_complete_raising_falls_back() -> None:
    def bad_complete(prompt: str) -> str:
        raise RuntimeError("boom")

    judge = LLMJudge(bad_complete, POLICY)
    decision = judge.decide(make_call(), [])
    assert decision.action == "block"
    assert decision.reason == "LLMJudge: judge error: RuntimeError"


def test_complete_raising_flag_when_no_block_on_error() -> None:
    def bad_complete(prompt: str) -> str:
        raise ValueError("nope")

    judge = LLMJudge(bad_complete, POLICY, block_on_error=False)
    decision = judge.decide(make_call(), [])
    assert decision.action == "flag"
    assert decision.reason == "LLMJudge: judge error: ValueError"


# ---------------------------------------------------------------------------
# decide() end-to-end with fake complete
# ---------------------------------------------------------------------------


def test_decide_allow_block_flag() -> None:
    judge = LLMJudge(lambda p: "ALLOW fine", POLICY)
    assert judge.decide(make_call(), []).action == "allow"

    judge = LLMJudge(lambda p: "BLOCK denied", POLICY)
    assert judge.decide(make_call(), []).action == "block"

    judge = LLMJudge(lambda p: "FLAG check", POLICY)
    assert judge.decide(make_call(), []).action == "flag"


# ---------------------------------------------------------------------------
# Adapter test (mirrors tests/test_monitors.py pattern)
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


@pytest.mark.anyio
async def test_adapter_block_reply_prevents_side_effect() -> None:
    """A BLOCK reply from the judge prevents the tool from executing."""
    reset_counter()
    judge = LLMJudge(lambda p: "BLOCK must not run", POLICY)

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
            monitor=judge,
            logger=logger,
        )

        assert get_counter() == 0
        assert len(result.messages) == 1
        assert result.messages[0].error is not None
        assert "must not run" in result.messages[0].error.message


@pytest.mark.anyio
async def test_adapter_allow_reply_runs_tool() -> None:
    """An ALLOW reply from the judge lets the tool execute."""
    reset_counter()
    judge = LLMJudge(lambda p: "ALLOW looks fine", POLICY)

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
            monitor=judge,
            logger=logger,
        )

        assert get_counter() == 1
        assert len(result.messages) == 1
        assert result.messages[0].error is None
