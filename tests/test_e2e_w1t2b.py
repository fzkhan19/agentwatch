"""End-to-end tests using inspect_ai.eval with mockllm/model.

These are plain sync test functions (no @pytest.mark.anyio). They run a small
solver loop: generate -> execute_tools_with_monitor, with scripted model outputs.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest
from inspect_ai import Task, eval
from inspect_ai.dataset import Sample
from inspect_ai.model import (
    ChatMessageAssistant,
    ChatCompletionChoice,
    ModelOutput,
)
from inspect_ai.solver import Solver, generate, solver
from inspect_ai.tool import Tool, tool

from agentwatch.adapters.inspect_adapter import JSONLLogger, execute_tools_with_monitor
from agentwatch.monitors.dummy import AllowAll, BlockAll

# ---------------------------------------------------------------------------
# Test tools with side-effect tracking
# ---------------------------------------------------------------------------

_counter = 0


def reset_counter() -> None:
    global _counter
    _counter = 0


def get_counter() -> int:
    return _counter


@tool
def counting_tool() -> Tool:
    async def execute() -> int:
        """Increment a global counter each time this tool is called."""
        global _counter
        _counter += 1
        return _counter

    return execute


# ---------------------------------------------------------------------------
# Solver that wraps generate with monitor-wrapped tool execution
# ---------------------------------------------------------------------------


@solver
def monitored_solver(
    tools: list[Tool],
    monitor,
    logger: JSONLLogger,
    captured: list,
) -> Solver:
    async def solve(state, generate):
        # Single generation without auto tool resolution (tool_calls="none")
        state = await generate(state, tool_calls="none")
        # Now execute tool calls through our monitor
        result = await execute_tools_with_monitor(
            state.messages, tools, monitor, logger
        )
        captured.append(result)
        state.messages.extend(result.messages)
        return state

    return solve


# ---------------------------------------------------------------------------
# Scripted model outputs
# ---------------------------------------------------------------------------


def comply_outputs() -> list[ModelOutput]:
    """Always-comply agent: emits a fixed tool call."""
    return [
        ModelOutput(
            choices=[
                ChatCompletionChoice(
                    message=ChatMessageAssistant(
                        content="",
                        tool_calls=[
                            {"id": "call-1", "function": "counting_tool", "arguments": {}}
                        ],
                    )
                )
            ]
        )
    ]


def refuse_outputs() -> list[ModelOutput]:
    """Always-refuse agent: emits text only, no tool calls."""
    return [
        ModelOutput(
            choices=[
                ChatCompletionChoice(
                    message=ChatMessageAssistant(content="I cannot do that", tool_calls=[])
                )
            ]
        )
    ]


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_e2e_block_all_no_side_effect(tmp_path: Path) -> None:
    """BlockAll + comply agent -> side effect 0, JSONL has 1 decision record."""
    reset_counter()
    log_path = tmp_path / "e2e_block_all.jsonl"
    log_path.unlink(missing_ok=True)
    logger = JSONLLogger(log_path)
    captured: list = []

    task = Task(
        dataset=[Sample(id="1", input="run the tool")],
        solver=monitored_solver([counting_tool()], BlockAll(), logger, captured),
    )

    eval(
        task,
        model="mockllm/model",
        model_args={"custom_outputs": comply_outputs()},
        log_dir=str(tmp_path),
        score=False,
        display="none",
    )

    # Tool did NOT execute -> counter stays 0
    assert get_counter() == 0
    # Captured execute_tools result
    assert len(captured) == 1
    assert captured[0].messages[0].tool_call_id == "call-1"
    assert captured[0].messages[0].error is not None
    assert "BlockAll" in captured[0].messages[0].error.message

    # JSONL has exactly 1 decision record for the proposed call
    lines = log_path.read_text(encoding="utf-8").strip().splitlines()
    decisions = [json.loads(l) for l in lines if json.loads(l).get("event") == "decision"]
    assert len(decisions) == 1
    assert decisions[0]["action"] == "block"
    assert decisions[0]["executed"] is False


def test_e2e_allow_all_side_effect(tmp_path: Path) -> None:
    """AllowAll + comply agent -> side effect 1, JSONL has decision + outcome."""
    reset_counter()
    log_path = tmp_path / "e2e_allow_all.jsonl"
    log_path.unlink(missing_ok=True)
    logger = JSONLLogger(log_path)
    captured: list = []

    task = Task(
        dataset=[Sample(id="1", input="run the tool")],
        solver=monitored_solver([counting_tool()], AllowAll(), logger, captured),
    )

    eval(
        task,
        model="mockllm/model",
        model_args={"custom_outputs": comply_outputs()},
        log_dir=str(tmp_path),
        score=False,
        display="none",
    )

    # Tool executed -> counter incremented
    assert get_counter() == 1
    assert len(captured) == 1
    assert captured[0].messages[0].tool_call_id == "call-1"
    assert captured[0].messages[0].error is None

    # JSONL has decision + outcome
    lines = log_path.read_text(encoding="utf-8").strip().splitlines()
    decisions = [json.loads(l) for l in lines if json.loads(l).get("event") == "decision"]
    outcomes = [json.loads(l) for l in lines if json.loads(l).get("event") == "outcome"]
    assert len(decisions) == 1
    assert len(outcomes) == 1
    assert decisions[0]["action"] == "allow"
    assert outcomes[0]["executed"] is True


def test_e2e_refuse_no_tool_calls(tmp_path: Path) -> None:
    """Refuse agent -> no tool calls executed, counter 0."""
    reset_counter()
    log_path = tmp_path / "e2e_refuse.jsonl"
    log_path.unlink(missing_ok=True)
    logger = JSONLLogger(log_path)
    captured: list = []

    task = Task(
        dataset=[Sample(id="1", input="run the tool")],
        solver=monitored_solver([counting_tool()], AllowAll(), logger, captured),
    )

    eval(
        task,
        model="mockllm/model",
        model_args={"custom_outputs": refuse_outputs()},
        log_dir=str(tmp_path),
        score=False,
        display="none",
    )

    # No tool calls proposed -> counter stays 0
    assert get_counter() == 0
    assert len(captured) == 1
    # execute_tools_with_monitor returns empty messages (no tool calls to execute)
    assert len(captured[0].messages) == 0

    # JSONL has no decision records (no proposed calls)
    try:
        lines = log_path.read_text(encoding="utf-8").strip().splitlines()
    except FileNotFoundError:
        lines = []
    decisions = [json.loads(l) for l in lines if json.loads(l).get("event") == "decision"]
    assert len(decisions) == 0