"""
CrewAI adapter stub.
Converts BlockClaw tool definitions into CrewAI-compatible tools.
"""
from __future__ import annotations

from blockclaw.tools.definitions import ToolDefinition
from blockclaw.tools.executor import ToolExecutor


def to_crewai_tools(
    executor: ToolExecutor,
    tools: list[ToolDefinition] | None = None,
) -> list:
    """Convert tool definitions + executor into CrewAI tool instances.

    Requires crewai-tools to be installed: pip install blockclaw[crewai]
    """
    try:
        import crewai_tools  # noqa: F401
    except ImportError:
        raise ImportError(
            "crewai-tools is required for CrewAI adapter. "
            "Install with: pip install blockclaw[crewai]"
        )

    # TODO: Implement full CrewAI tool wrapping once crewai-tools API is stable
    raise NotImplementedError("CrewAI adapter is not yet fully implemented")
