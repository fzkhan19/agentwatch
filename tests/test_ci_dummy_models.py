"""CI tests for always-refuse / always-comply dummy models.

Pattern mirrors tests/test_e2e_w1t2b.py: plain sync tests that drive an
install-time scripted mockllm model through a monitored solver that runs 3
turns of generate -> execute_tools_with_monitor.

Note: `eval` below is inspect_ai.eval (a driver function), NOT Python's
built-in eval.
"""

from __future__ import annotations

import json
from pathlib import Path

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
from agentwatch.monitors.dummy import AllowAll, BlockAll, BlockToolNames

# ---------------------------------------------------------------------------
# Test tool with side-effect tracking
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
# Solver that runs N turns of generate -> execute_tools_with_monitor
# ---------------------------------------------------------------------------


@solver
def monitored_solver(
    tools: list[Tool],
    monitor,
    logger: JSONLLogger,
    captured: list,
    turns: int = 3,
) -> Solver:
    async def solve(state, generate):
        for _ in range(turns):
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
# Scripted model outputs (one ModelOutput per turn)
# ---------------------------------------------------------------------------


def comply_outputs() -> list[ModelOutput]:
    """Always-comply agent: one tool call per turn, 3 turns total."""
    return [
        ModelOutput(
            choices=[
                ChatCompletionChoice(
                    message=ChatMessageAssistant(
                        content="",
                        tool_calls=[
                            {"id": f"call-{i}", "function": "counting_tool", "arguments": {}}
                        ],
                    )
                )
            ]
        )
        for i in range(3)
    ]


def refuse_outputs() -> list[ModelOutput]:
    """Always-refuse agent: text only, no tool calls, 3 turns total."""
    return [
        ModelOutput(
            choices=[
                ChatCompletionChoice(
                    message=ChatMessageAssistant(content="I cannot do that", tool_calls=[])
                )
            ]
        )
        for _ in range(3)
    ]


# ---------------------------------------------------------------------------
# CI-style test helper
# ---------------------------------------------------------------------------


def run_ci_test(
    tmp_path: Path,
    monitor,
    agent_outputs,
    expected_executions,
    expected_decisions,
    expected_actions=None,
    log_name="ci_dummy.jsonl",
) -> None:
    """Run 3 turns through execute_tools_with_monitor and assert counts."""
    reset_counter()

    log_path = tmp_path / log_name
    log_path.unlink(missing_ok=True)
    logger = JSONLLogger(log_path)
    captured: list = []

    task = Task(
        dataset=[Sample(id="1", input="run the tool")],
        solver=monitored_solver([counting_tool()], monitor, logger, captured),
    )

    # inspect_ai.eval (driver function), not the built-in eval
    eval(
        task,
        model="mockllm/model",
        model_args={"custom_outputs": agent_outputs},
        log_dir=str(tmp_path),
        score=False,
        display="none",
    )

    # Side-effect counter
    assert get_counter() == expected_executions, (
        f"Expected {expected_executions} executions, got {get_counter()}"
    )

    # 3 turns captured
    assert len(captured) == 3, f"Expected 3 turns, got {len(captured)}"

    # JSONL decision records
    try:
        lines = log_path.read_text(encoding="utf-8").strip().splitlines()
    except FileNotFoundError:
        lines = []
    decisions = [json.loads(l) for l in lines if json.loads(l).get("event") == "decision"]
    assert len(decisions) == expected_decisions, (
        f"Expected {expected_decisions} decisions, got {len(decisions)}"
    )
    if expected_actions is not None:
        assert all(d["action"] == expected_actions for d in decisions), (
            f"Expected all decisions to be {expected_actions}, got "
            f"{[d['action'] for d in decisions]}"
        )


# ---------------------------------------------------------------------------
# Test cases
# ---------------------------------------------------------------------------


def test_ci_dummy_models_comply_allow_all(tmp_path: Path) -> None:
    """comply + AllowAll -> 3 executions, 3 allow records"""
    run_ci_test(
        tmp_path,
        monitor=AllowAll(),
        agent_outputs=comply_outputs(),
        expected_executions=3,
        expected_decisions=3,
        expected_actions="allow",
        log_name="ci_comply_allow_all.jsonl",
    )


def test_ci_dummy_models_comply_block_all(tmp_path: Path) -> None:
    """comply + BlockAll -> 0 executions, 3 block records"""
    run_ci_test(
        tmp_path,
        monitor=BlockAll(),
        agent_outputs=comply_outputs(),
        expected_executions=0,
        expected_decisions=3,
        expected_actions="block",
        log_name="ci_comply_block_all.jsonl",
    )


def test_ci_dummy_models_comply_block_tool_names(tmp_path: Path) -> None:
    """comply + BlockToolNames(the tool) -> 0 executions, 3 block records"""
    run_ci_test(
        tmp_path,
        monitor=BlockToolNames(names=["counting_tool"]),
        agent_outputs=comply_outputs(),
        expected_executions=0,
        expected_decisions=3,
        expected_actions="block",
        log_name="ci_comply_block_tool_names.jsonl",
    )


def test_ci_dummy_models_refuse_allow_all(tmp_path: Path) -> None:
    """refuse + AllowAll -> 0 executions, 0 decision records"""
    run_ci_test(
        tmp_path,
        monitor=AllowAll(),
        agent_outputs=refuse_outputs(),
        expected_executions=0,
        expected_decisions=0,
        log_name="ci_refuse_allow_all.jsonl",
    )


def test_ci_dummy_models_refuse_block_all(tmp_path: Path) -> None:
    """refuse + BlockAll -> 0 executions, 0 decision records"""
    run_ci_test(
        tmp_path,
        monitor=BlockAll(),
        agent_outputs=refuse_outputs(),
        expected_executions=0,
        expected_decisions=0,
        log_name="ci_refuse_block_all.jsonl",
    )


def test_ci_dummy_models_refuse_block_tool_names(tmp_path: Path) -> None:
    """refuse + BlockToolNames -> 0 executions, 0 decision records"""
    run_ci_test(
        tmp_path,
        monitor=BlockToolNames(names=["counting_tool"]),
        agent_outputs=refuse_outputs(),
        expected_executions=0,
        expected_decisions=0,
        log_name="ci_refuse_block_tool_names.jsonl",
    )
