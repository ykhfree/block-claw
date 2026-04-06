"""
AutoGen adapter stub.
Converts BlockClaw tool definitions into AutoGen-compatible function definitions.
"""
from __future__ import annotations

from blockclaw.tools.definitions import ToolDefinition
from blockclaw.tools.executor import ToolExecutor


def to_autogen_functions(
    executor: ToolExecutor,
    tools: list[ToolDefinition] | None = None,
) -> list:
    """Convert tool definitions into AutoGen-compatible function specs.

    Requires pyautogen to be installed.
    """
    # AutoGen uses OpenAI-compatible function schemas, so reuse the OpenAI adapter
    from blockclaw.adapters.openai import to_openai_functions

    return to_openai_functions(tools)
