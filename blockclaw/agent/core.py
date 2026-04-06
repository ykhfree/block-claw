"""
BlockClaw Agent — self-contained AI agent for blockchain operations.
Uses LLM function calling (Grok/OpenAI-compatible) via BlockClawToolkit.
"""
from __future__ import annotations

import json
import logging
from typing import Any

from blockclaw.adapters.openai import to_openai_functions
from blockclaw.config import BlockClawConfig
from blockclaw.llm import create_llm_client
from blockclaw.llm.base import SYSTEM_PROMPT, LLMClient, Message
from blockclaw.tools.toolkit import BlockClawToolkit

logger = logging.getLogger(__name__)

MAX_TOOL_ROUNDS = 10  # Safety limit for tool calling loops


class BlockClawAgent:
    """
    Self-contained AI agent that uses LLM function calling for blockchain operations.

    Usage:
        agent = BlockClawAgent(chains=["solana"])
        result = await agent.process("What is my SOL balance?")
    """

    def __init__(
        self,
        toolkit: BlockClawToolkit | None = None,
        config: BlockClawConfig | None = None,
        llm_client: LLMClient | None = None,
        chains: list[str] | None = None,
        **toolkit_kwargs: Any,
    ):
        self._config = config or BlockClawConfig()
        self._toolkit = toolkit or BlockClawToolkit(
            chains=chains, config=self._config, **toolkit_kwargs
        )
        self._llm = llm_client or create_llm_client(config=self._config)
        self._tools_schema = to_openai_functions()
        self._conversation: list[Message] = [
            Message(role="system", content=SYSTEM_PROMPT),
        ]

        logger.info(
            "BlockClawAgent started (chains=%s, model=%s)",
            [c.value for c in self._toolkit.supported_chains],
            self._config.llm_model,
        )

    async def process(self, user_input: str) -> str:
        """Process a natural language command via LLM function calling.

        The LLM decides which tools to call. Results are fed back to the LLM
        until it produces a final text response.
        """
        self._conversation.append(Message(role="user", content=user_input))

        for _ in range(MAX_TOOL_ROUNDS):
            response = await self._llm.chat(
                messages=self._conversation,
                tools=self._tools_schema,
            )

            if not response.has_tool_calls:
                # LLM returned a text response — done
                content = response.content or "Done."
                self._conversation.append(Message(role="assistant", content=content))
                return content

            # LLM wants to call tools — execute them
            self._conversation.append(
                self._llm.build_assistant_tool_call_message(response)
            )

            for tool_call in response.tool_calls:
                result = await self._execute_tool_call(tool_call)
                self._conversation.append(
                    self._llm.build_tool_result_message(tool_call.id, result)
                )

        # Safety: exceeded max rounds
        return "Reached maximum tool calling rounds. Please try a simpler request."

    async def _execute_tool_call(self, tool_call) -> str:
        """Execute a single tool call and return the result string."""
        try:
            args = json.loads(tool_call.arguments)
            logger.info("Tool call: %s(%s)", tool_call.name, args)
            return await self._toolkit.execute(tool_call.name, **args)
        except json.JSONDecodeError:
            error = f"Invalid arguments for {tool_call.name}: {tool_call.arguments}"
            logger.error(error)
            return error
        except Exception as e:
            error = f"Tool {tool_call.name} failed: {e}"
            logger.error(error)
            return error

    def reset_conversation(self) -> None:
        """Clear conversation history, keeping only the system prompt."""
        self._conversation = [Message(role="system", content=SYSTEM_PROMPT)]

    @property
    def conversation_length(self) -> int:
        """Number of messages in current conversation (excluding system)."""
        return len(self._conversation) - 1

    @property
    def toolkit(self) -> BlockClawToolkit:
        return self._toolkit
