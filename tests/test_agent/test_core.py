"""Tests for BlockClawAgent with mocked LLM."""
from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from blockclaw.agent.core import BlockClawAgent
from blockclaw.llm.client import LLMClient, LLMResponse, ToolCall
from blockclaw.tools.toolkit import BlockClawToolkit


def _make_agent(llm_responses: list[LLMResponse]) -> BlockClawAgent:
    """Create an agent with a mocked LLM that returns pre-defined responses."""
    toolkit = BlockClawToolkit(chains=["solana"])

    mock_llm = AsyncMock(spec=LLMClient)
    mock_llm.chat = AsyncMock(side_effect=llm_responses)
    mock_llm.build_tool_result_message = LLMClient.build_tool_result_message.__get__(mock_llm)
    mock_llm.build_assistant_tool_call_message = (
        LLMClient.build_assistant_tool_call_message.__get__(mock_llm)
    )

    agent = BlockClawAgent(toolkit=toolkit, llm_client=mock_llm)
    return agent


class TestBlockClawAgentLLM:
    @pytest.mark.asyncio
    async def test_simple_text_response(self):
        """LLM returns text without tool calls."""
        agent = _make_agent([
            LLMResponse(content="Hello! How can I help you with blockchain today?"),
        ])
        result = await agent.process("hello")
        assert "Hello" in result
        assert agent.conversation_length == 2  # user + assistant

    @pytest.mark.asyncio
    async def test_single_tool_call(self):
        """LLM calls get_balance, then summarizes the result."""
        agent = _make_agent([
            # First response: LLM decides to call a tool
            LLMResponse(
                tool_calls=[
                    ToolCall(
                        id="call_1",
                        name="blockclaw_get_balance",
                        arguments='{"chain": "solana"}',
                    )
                ]
            ),
            # Second response: LLM summarizes the tool result
            LLMResponse(content="Your Solana wallet has 1.23 SOL."),
        ])

        result = await agent.process("What is my balance?")
        assert "1.23 SOL" in result
        # user + assistant(tool_call) + tool_result + assistant(text)
        assert agent.conversation_length == 4

    @pytest.mark.asyncio
    async def test_multi_tool_calls(self):
        """LLM calls two tools in sequence."""
        agent = _make_agent([
            # First: get balance
            LLMResponse(
                tool_calls=[
                    ToolCall(
                        id="call_1",
                        name="blockclaw_get_balance",
                        arguments='{"chain": "solana"}',
                    )
                ]
            ),
            # Second: get wallet info
            LLMResponse(
                tool_calls=[
                    ToolCall(
                        id="call_2",
                        name="blockclaw_get_wallet_info",
                        arguments='{"chain": "solana"}',
                    )
                ]
            ),
            # Third: summarize
            LLMResponse(content="Balance is 1.23 SOL. Wallet type: software."),
        ])

        result = await agent.process("Tell me about my wallet and balance")
        assert "1.23 SOL" in result
        assert "software" in result

    @pytest.mark.asyncio
    async def test_tool_call_with_invalid_json(self):
        """Agent handles malformed tool arguments gracefully."""
        agent = _make_agent([
            LLMResponse(
                tool_calls=[
                    ToolCall(id="call_1", name="blockclaw_get_balance", arguments="not json"),
                ]
            ),
            LLMResponse(content="Sorry, I had trouble checking your balance."),
        ])

        result = await agent.process("balance")
        assert "Sorry" in result

    @pytest.mark.asyncio
    async def test_unknown_tool_handled(self):
        """Agent handles LLM calling a nonexistent tool."""
        agent = _make_agent([
            LLMResponse(
                tool_calls=[
                    ToolCall(
                        id="call_1",
                        name="nonexistent_tool",
                        arguments='{"chain": "solana"}',
                    ),
                ]
            ),
            LLMResponse(content="Let me try a different approach."),
        ])

        result = await agent.process("do something weird")
        assert "different approach" in result

    @pytest.mark.asyncio
    async def test_reset_conversation(self):
        """Conversation reset clears history."""
        agent = _make_agent([
            LLMResponse(content="Hi!"),
        ])
        await agent.process("hello")
        assert agent.conversation_length == 2

        agent.reset_conversation()
        assert agent.conversation_length == 0

    @pytest.mark.asyncio
    async def test_create_wallet_via_tool(self):
        """Full flow: LLM calls create_wallet tool."""
        agent = _make_agent([
            LLMResponse(
                tool_calls=[
                    ToolCall(
                        id="call_1",
                        name="blockclaw_create_wallet",
                        arguments='{"chain": "solana"}',
                    )
                ]
            ),
            LLMResponse(content="I've created a new Solana wallet for you."),
        ])

        result = await agent.process("create a new wallet")
        assert "created" in result.lower() or "Created" in result

    @pytest.mark.asyncio
    async def test_swap_via_tool(self):
        """Full flow: LLM calls swap tool."""
        agent = _make_agent([
            LLMResponse(
                tool_calls=[
                    ToolCall(
                        id="call_1",
                        name="blockclaw_swap_token",
                        arguments='{"chain": "solana", "from_token": "SOL", "to_token": "USDC", "amount": 5.0}',
                    )
                ]
            ),
            LLMResponse(content="Successfully swapped 5 SOL for USDC."),
        ])

        result = await agent.process("swap 5 SOL to USDC")
        assert "swapped" in result.lower() or "SOL" in result
