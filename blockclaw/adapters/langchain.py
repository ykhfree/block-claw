"""
LangChain adapter.
Converts BlockClaw tool definitions into LangChain StructuredTool instances.
"""
from __future__ import annotations

import asyncio
from typing import Any

from pydantic import Field, create_model

from blockclaw.tools.definitions import ALL_TOOLS, ToolDefinition
from blockclaw.tools.executor import ToolExecutor


def _run_sync(make_coro):
    """Run coroutine synchronously; raise clear error if already in an event loop.

    Accepts a zero-arg callable that returns a coroutine, so the coroutine is
    only created after the event-loop check passes (avoids unawaited-coroutine warnings).
    """
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(make_coro())
    raise RuntimeError(
        "Cannot call synchronous BlockClaw handler inside a running asyncio event loop. "
        "Use the async variant instead: await tool.ainvoke(...)"
    )


_TYPE_MAP = {
    "string": str,
    "number": float,
    "integer": int,
    "boolean": bool,
}


def _build_pydantic_model(defn: ToolDefinition) -> type:
    """Dynamically create a Pydantic model from a ToolDefinition's parameters."""
    fields: dict[str, Any] = {}
    for param in defn.parameters:
        py_type = _TYPE_MAP.get(param.type, str)
        if not param.required:
            py_type = py_type | None  # type: ignore
        default = ... if param.required else param.default
        fields[param.name] = (py_type, Field(default=default, description=param.description))
    model_name = defn.name.replace("blockclaw_", "").title().replace("_", "") + "Input"
    return create_model(model_name, **fields)


def to_langchain_tools(
    executor: ToolExecutor,
    tools: list[ToolDefinition] | None = None,
) -> list:
    """Convert tool definitions + executor into LangChain StructuredTool instances."""
    from langchain_core.tools import StructuredTool

    tools = tools or ALL_TOOLS
    result = []
    for defn in tools:
        schema = _build_pydantic_model(defn)
        name = defn.name

        async def _acall(_name=name, **kwargs):
            return await executor.execute(_name, **kwargs)

        def _call(_name=name, **kwargs):
            return _run_sync(lambda: executor.execute(_name, **kwargs))

        tool = StructuredTool.from_function(
            func=_call,
            coroutine=_acall,
            name=defn.name,
            description=defn.description,
            args_schema=schema,
        )
        result.append(tool)
    return result
