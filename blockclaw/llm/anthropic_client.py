"""
Anthropic (Claude) LLM client.
Translates between BlockClaw's common message format and Anthropic's tool_use API.
"""
from __future__ import annotations

import json
import logging
from collections.abc import Sequence

from blockclaw.config import BlockClawConfig
from blockclaw.llm.base import LLMResponse, Message, ToolCall

logger = logging.getLogger(__name__)


class AnthropicClient:
    """LLM client using the Anthropic SDK. Satisfies the LLMClient protocol."""

    def __init__(self, config: BlockClawConfig):
        self._config = config
        self._model = config.llm_model
        self._client = self._create_client()

        logger.info("AnthropicClient initialized (model=%s)", self._model)

    def _create_client(self):
        from anthropic import AsyncAnthropic

        api_key = self._resolve_api_key()
        return AsyncAnthropic(api_key=api_key)

    def _resolve_api_key(self) -> str:
        api_key = self._config.llm_api_key
        if not api_key:
            import os

            from dotenv import load_dotenv

            load_dotenv()
            api_key = os.getenv("ANTHROPIC_API_KEY")

        if not api_key:
            raise ValueError(
                "No API key found. Set BLOCKCLAW_LLM_API_KEY or "
                "ANTHROPIC_API_KEY environment variable."
            )
        return api_key

    async def chat(
        self,
        messages: Sequence[Message | dict],
        tools: list[dict] | None = None,
    ) -> LLMResponse:
        # Separate system prompt from messages
        system_prompt = None
        conversation = []
        for m in messages:
            msg = m.to_dict() if isinstance(m, Message) else m
            if msg["role"] == "system":
                system_prompt = msg["content"]
            else:
                conversation.append(self._to_anthropic_message(msg))

        kwargs: dict = {
            "model": self._model,
            "messages": conversation,
            "max_tokens": 4096,
        }
        if system_prompt:
            kwargs["system"] = system_prompt
        if tools:
            kwargs["tools"] = self._convert_tools(tools)

        response = await self._client.messages.create(**kwargs)
        return self._parse_response(response)

    def _to_anthropic_message(self, msg: dict) -> dict:
        """Convert a common-format message to Anthropic format."""
        role = msg["role"]

        if role == "tool":
            # Anthropic: tool results are sent as user messages with tool_result content
            return {
                "role": "user",
                "content": [
                    {
                        "type": "tool_result",
                        "tool_use_id": msg.get("tool_call_id", ""),
                        "content": msg.get("content", ""),
                    }
                ],
            }

        if role == "assistant" and msg.get("tool_calls"):
            # Anthropic: assistant tool calls are content blocks of type tool_use
            content = []
            if msg.get("content"):
                content.append({"type": "text", "text": msg["content"]})
            for tc in msg["tool_calls"]:
                content.append({
                    "type": "tool_use",
                    "id": tc["id"],
                    "name": tc["function"]["name"],
                    "input": json.loads(tc["function"]["arguments"]),
                })
            return {"role": "assistant", "content": content}

        # Regular user or assistant text message
        return {"role": role, "content": msg.get("content", "")}

    def _convert_tools(self, openai_tools: list[dict]) -> list[dict]:
        """Convert OpenAI function-calling tool schema to Anthropic format."""
        anthropic_tools = []
        for tool in openai_tools:
            func = tool["function"]
            anthropic_tools.append({
                "name": func["name"],
                "description": func.get("description", ""),
                "input_schema": func.get("parameters", {"type": "object", "properties": {}}),
            })
        return anthropic_tools

    def _parse_response(self, response) -> LLMResponse:
        """Parse Anthropic response into common LLMResponse."""
        content_text = None
        tool_calls = []

        for block in response.content:
            if block.type == "text":
                content_text = block.text
            elif block.type == "tool_use":
                tool_calls.append(
                    ToolCall(
                        id=block.id,
                        name=block.name,
                        arguments=json.dumps(block.input),
                    )
                )

        return LLMResponse(content=content_text, tool_calls=tool_calls)

    def build_tool_result_message(self, tool_call_id: str, result: str) -> Message:
        return Message(role="tool", content=result, tool_call_id=tool_call_id)

    def build_assistant_tool_call_message(self, response: LLMResponse) -> Message:
        return Message(
            role="assistant",
            content=response.content,
            tool_calls=[
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {"name": tc.name, "arguments": tc.arguments},
                }
                for tc in response.tool_calls
            ],
        )
