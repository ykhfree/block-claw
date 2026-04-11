"""
OpenAI function calling adapter.
Converts BlockClaw tool definitions into OpenAI-compatible JSON schema.
Works with any framework that accepts OpenAI-style function definitions.
"""
from __future__ import annotations

import asyncio
import json
from collections.abc import Callable

from blockclaw.tools.definitions import ALL_TOOLS, ToolDefinition, ToolParameter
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
        "Use the async variant instead: await handler.async_handle(...)"
    )


_TYPE_MAP = {
    "string": "string",
    "number": "number",
    "integer": "integer",
    "boolean": "boolean",
}


def _param_to_json_schema(param: ToolParameter) -> dict:
    schema: dict = {"type": _TYPE_MAP.get(param.type, "string"), "description": param.description}
    if param.enum:
        schema["enum"] = param.enum
    return schema


def _to_json_schema(parameters: list[ToolParameter]) -> dict:
    properties = {}
    required = []
    for param in parameters:
        properties[param.name] = _param_to_json_schema(param)
        if param.required:
            required.append(param.name)
    return {
        "type": "object",
        "properties": properties,
        "required": required,
    }


def to_openai_functions(tools: list[ToolDefinition] | None = None) -> list[dict]:
    """Return tool definitions as OpenAI function-calling compatible dicts."""
    tools = tools or ALL_TOOLS
    return [
        {
            "type": "function",
            "function": {
                "name": defn.name,
                "description": defn.description,
                "parameters": _to_json_schema(defn.parameters),
            },
        }
        for defn in tools
    ]


def create_handler(executor: ToolExecutor) -> Callable:
    """Create a handler function that processes OpenAI tool_call responses."""

    async def _handle_async(tool_call: dict) -> str:
        name = tool_call["function"]["name"]
        args = json.loads(tool_call["function"]["arguments"])
        return await executor.execute(name, **args)

    def handle(tool_call: dict) -> str:
        name = tool_call["function"]["name"]
        args = json.loads(tool_call["function"]["arguments"])
        return _run_sync(lambda: executor.execute(name, **args))

    handle.async_handle = _handle_async  # type: ignore
    return handle
