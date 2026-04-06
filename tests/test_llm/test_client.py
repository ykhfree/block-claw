"""Tests for LLM base types and client protocol."""
from __future__ import annotations

from blockclaw.llm.base import LLMClient, LLMResponse, Message, ToolCall


class TestMessage:
    def test_user_message_to_dict(self):
        m = Message(role="user", content="hello")
        d = m.to_dict()
        assert d == {"role": "user", "content": "hello"}

    def test_tool_message_to_dict(self):
        m = Message(role="tool", content="result", tool_call_id="tc_123")
        d = m.to_dict()
        assert d["role"] == "tool"
        assert d["content"] == "result"
        assert d["tool_call_id"] == "tc_123"

    def test_assistant_tool_calls_to_dict(self):
        m = Message(
            role="assistant",
            content=None,
            tool_calls=[
                {"id": "tc_1", "type": "function", "function": {"name": "foo", "arguments": "{}"}}
            ],
        )
        d = m.to_dict()
        assert d["role"] == "assistant"
        assert "content" not in d
        assert len(d["tool_calls"]) == 1

    def test_minimal_message_to_dict(self):
        m = Message(role="system", content="You are helpful.")
        d = m.to_dict()
        assert d == {"role": "system", "content": "You are helpful."}
        assert "tool_calls" not in d
        assert "tool_call_id" not in d


class TestLLMResponse:
    def test_text_response(self):
        r = LLMResponse(content="Hello!")
        assert r.content == "Hello!"
        assert r.has_tool_calls is False

    def test_tool_call_response(self):
        r = LLMResponse(
            content=None,
            tool_calls=[ToolCall(id="tc_1", name="get_balance", arguments='{"chain":"solana"}')],
        )
        assert r.has_tool_calls is True
        assert r.tool_calls[0].name == "get_balance"

    def test_empty_response(self):
        r = LLMResponse()
        assert r.content is None
        assert r.has_tool_calls is False


class TestToolCall:
    def test_basic(self):
        tc = ToolCall(id="tc_1", name="blockclaw_get_balance", arguments='{"chain": "solana"}')
        assert tc.id == "tc_1"
        assert tc.name == "blockclaw_get_balance"


class TestLLMClientProtocol:
    def test_openai_client_satisfies_protocol(self):
        """OpenAIClient should satisfy LLMClient protocol at the class level."""
        from blockclaw.llm.openai_client import OpenAIClient

        assert issubclass(type, type)  # sanity
        # Protocol check: verify the class has required methods
        assert hasattr(OpenAIClient, "chat")
        assert hasattr(OpenAIClient, "build_tool_result_message")
        assert hasattr(OpenAIClient, "build_assistant_tool_call_message")

    def test_anthropic_client_has_required_methods(self):
        from blockclaw.llm.anthropic_client import AnthropicClient

        assert hasattr(AnthropicClient, "chat")
        assert hasattr(AnthropicClient, "build_tool_result_message")
        assert hasattr(AnthropicClient, "build_assistant_tool_call_message")

    def test_google_client_has_required_methods(self):
        from blockclaw.llm.google_client import GoogleClient

        assert hasattr(GoogleClient, "chat")
        assert hasattr(GoogleClient, "build_tool_result_message")
        assert hasattr(GoogleClient, "build_assistant_tool_call_message")
