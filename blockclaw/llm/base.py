"""
LLM client protocol and shared data types.
All LLM client implementations must satisfy the LLMClient protocol.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

SYSTEM_PROMPT = (
    "You are BlockClaw, an AI blockchain assistant. "
    "You help users perform blockchain operations like checking balances, "
    "sending tokens, swapping tokens, and managing wallets. "
    "Use the available tools to fulfill user requests. "
    "Be concise and helpful."
)


@dataclass
class Message:
    """A single message in the conversation."""

    role: str  # "system", "user", "assistant", "tool"
    content: str | None = None
    tool_calls: list[dict] | None = None
    tool_call_id: str | None = None
    name: str | None = None

    def to_dict(self) -> dict:
        d: dict = {"role": self.role}
        if self.content is not None:
            d["content"] = self.content
        if self.tool_calls is not None:
            d["tool_calls"] = self.tool_calls
        if self.tool_call_id is not None:
            d["tool_call_id"] = self.tool_call_id
        if self.name is not None:
            d["name"] = self.name
        return d


@dataclass
class ToolCall:
    """A parsed tool call from the LLM response."""

    id: str
    name: str
    arguments: str  # JSON string


@dataclass
class LLMResponse:
    """Parsed response from the LLM."""

    content: str | None = None
    tool_calls: list[ToolCall] = field(default_factory=list)

    @property
    def has_tool_calls(self) -> bool:
        return len(self.tool_calls) > 0


@runtime_checkable
class LLMClient(Protocol):
    """Protocol that all LLM client implementations must satisfy."""

    async def chat(
        self,
        messages: Sequence[Message | dict],
        tools: list[dict] | None = None,
    ) -> LLMResponse:
        """Send messages to the LLM and return a parsed response."""
        ...

    def build_tool_result_message(self, tool_call_id: str, result: str) -> Message:
        """Build a tool result message to send back to the LLM."""
        ...

    def build_assistant_tool_call_message(self, response: LLMResponse) -> Message:
        """Build an assistant message containing tool calls."""
        ...
