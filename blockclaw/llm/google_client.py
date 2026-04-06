"""
Google Gemini LLM client.
Translates between BlockClaw's common message format and Google's Gemini API.
"""
from __future__ import annotations

import json
import logging
from collections.abc import Sequence

from blockclaw.config import BlockClawConfig
from blockclaw.llm.base import LLMResponse, Message, ToolCall

logger = logging.getLogger(__name__)


class GoogleClient:
    """LLM client using the Google GenAI SDK. Satisfies the LLMClient protocol."""

    def __init__(self, config: BlockClawConfig):
        self._config = config
        self._model = config.llm_model
        self._client = self._create_client()

        logger.info("GoogleClient initialized (model=%s)", self._model)

    def _create_client(self):
        from google import genai

        api_key = self._resolve_api_key()
        return genai.Client(api_key=api_key)

    def _resolve_api_key(self) -> str:
        api_key = self._config.llm_api_key
        if not api_key:
            import os

            from dotenv import load_dotenv

            load_dotenv()
            api_key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")

        if not api_key:
            raise ValueError(
                "No API key found. Set BLOCKCLAW_LLM_API_KEY, "
                "GOOGLE_API_KEY, or GEMINI_API_KEY environment variable."
            )
        return api_key

    async def chat(
        self,
        messages: Sequence[Message | dict],
        tools: list[dict] | None = None,
    ) -> LLMResponse:
        from google.genai import types

        # Build contents and extract system instruction
        system_instruction = None
        contents = []
        for m in messages:
            msg = m.to_dict() if isinstance(m, Message) else m
            if msg["role"] == "system":
                system_instruction = msg["content"]
            else:
                contents.append(self._to_gemini_content(msg))

        # Build tool declarations
        gemini_tools = None
        if tools:
            gemini_tools = [types.Tool(function_declarations=self._convert_tools(tools))]

        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            tools=gemini_tools,
        )

        response = await self._client.aio.models.generate_content(
            model=self._model,
            contents=contents,
            config=config,
        )

        return self._parse_response(response)

    def _to_gemini_content(self, msg: dict) -> dict:
        """Convert a common-format message to Gemini content format."""
        from google.genai import types

        role = msg["role"]

        if role == "tool":
            # Gemini: tool results are sent as function responses
            return types.Content(
                role="user",
                parts=[
                    types.Part.from_function_response(
                        name=msg.get("name", "tool"),
                        response={"result": msg.get("content", "")},
                    )
                ],
            )

        if role == "assistant" and msg.get("tool_calls"):
            # Gemini: assistant function calls
            parts = []
            if msg.get("content"):
                parts.append(types.Part.from_text(text=msg["content"]))
            for tc in msg["tool_calls"]:
                parts.append(
                    types.Part.from_function_call(
                        name=tc["function"]["name"],
                        args=json.loads(tc["function"]["arguments"]),
                    )
                )
            return types.Content(role="model", parts=parts)

        # Gemini uses "model" instead of "assistant"
        gemini_role = "model" if role == "assistant" else "user"
        return types.Content(
            role=gemini_role,
            parts=[types.Part.from_text(text=msg.get("content", ""))],
        )

    def _convert_tools(self, openai_tools: list[dict]) -> list[dict]:
        """Convert OpenAI function-calling tool schema to Gemini function declarations."""
        declarations = []
        for tool in openai_tools:
            func = tool["function"]
            params = func.get("parameters", {})
            # Gemini doesn't support the 'required' field at top level of parameters
            # in the same way; pass properties directly
            declarations.append({
                "name": func["name"],
                "description": func.get("description", ""),
                "parameters": params,
            })
        return declarations

    def _parse_response(self, response) -> LLMResponse:
        """Parse Gemini response into common LLMResponse."""
        content_text = None
        tool_calls = []

        if not response.candidates:
            return LLMResponse(content="No response generated.")

        candidate = response.candidates[0]
        for part in candidate.content.parts:
            if part.text:
                content_text = part.text
            elif part.function_call:
                fc = part.function_call
                tool_calls.append(
                    ToolCall(
                        id=f"gemini_{fc.name}_{id(fc)}",
                        name=fc.name,
                        arguments=json.dumps(dict(fc.args)) if fc.args else "{}",
                    )
                )

        return LLMResponse(content=content_text, tool_calls=tool_calls)

    def build_tool_result_message(self, tool_call_id: str, result: str) -> Message:
        # Extract function name from tool_call_id (gemini_{name}_{hash})
        parts = tool_call_id.split("_", 2)
        name = parts[1] if len(parts) > 1 else "tool"
        return Message(role="tool", content=result, tool_call_id=tool_call_id, name=name)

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
