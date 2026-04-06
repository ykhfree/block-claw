"""
OpenAI-compatible LLM client.
Works with Grok (xAI), OpenAI, Groq, and any OpenAI-compatible provider.
"""
from __future__ import annotations

import logging
from collections.abc import Sequence

from blockclaw.config import BlockClawConfig
from blockclaw.llm.base import LLMResponse, Message, ToolCall

logger = logging.getLogger(__name__)


class OpenAIClient:
    """LLM client using the OpenAI SDK. Satisfies the LLMClient protocol."""

    def __init__(self, config: BlockClawConfig):
        self._config = config
        self._model = config.llm_model
        self._client = self._create_client()

        logger.info("OpenAIClient initialized (model=%s)", self._model)

    def _create_client(self):
        from openai import AsyncOpenAI

        api_key = self._resolve_api_key()
        return AsyncOpenAI(
            api_key=api_key,
            base_url=self._config.get_llm_base_url(),
        )

    def _resolve_api_key(self) -> str:
        api_key = self._config.llm_api_key
        if not api_key:
            import os

            from dotenv import load_dotenv

            load_dotenv()

            key_map = {
                "grok": "GROK_API_KEY",
                "openai": "OPENAI_API_KEY",
                "groq": "GROQ_API_KEY",
            }
            env_var = key_map.get(self._config.llm_provider, "OPENAI_API_KEY")
            api_key = os.getenv(env_var)

        if not api_key:
            raise ValueError(
                f"No API key found. Set BLOCKCLAW_LLM_API_KEY or "
                f"{self._config.llm_provider.upper()}_API_KEY environment variable."
            )
        return api_key

    async def chat(
        self,
        messages: Sequence[Message | dict],
        tools: list[dict] | None = None,
    ) -> LLMResponse:
        msg_dicts = [m.to_dict() if isinstance(m, Message) else m for m in messages]

        kwargs: dict = {"model": self._model, "messages": msg_dicts}
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"

        response = await self._client.chat.completions.create(**kwargs)
        choice = response.choices[0]

        tool_calls = []
        if choice.message.tool_calls:
            for tc in choice.message.tool_calls:
                tool_calls.append(
                    ToolCall(id=tc.id, name=tc.function.name, arguments=tc.function.arguments)
                )

        return LLMResponse(content=choice.message.content, tool_calls=tool_calls)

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
