"""Tests for LangChain adapter."""
from __future__ import annotations

import pytest

from blockclaw.adapters.langchain import to_langchain_tools
from blockclaw.chains.registry import ChainRegistry
from blockclaw.chains.solana.client import SolanaChainClient
from blockclaw.tools.definitions import ALL_TOOLS
from blockclaw.tools.executor import ToolExecutor
from blockclaw.types import ChainId
from blockclaw.wallet.manager import WalletManager
from blockclaw.wallet.software import SoftwareWallet


@pytest.fixture
def executor():
    wm = WalletManager()
    wm.add_wallet(SoftwareWallet(chain=ChainId.SOLANA))
    reg = ChainRegistry()
    reg.register(ChainId.SOLANA, SolanaChainClient)
    return ToolExecutor(chain_registry=reg, wallet_manager=wm)


class TestLangChainAdapter:
    def test_returns_correct_count(self, executor):
        tools = to_langchain_tools(executor)
        assert len(tools) == len(ALL_TOOLS)

    def test_tool_names_match(self, executor):
        tools = to_langchain_tools(executor)
        names = {t.name for t in tools}
        expected_names = {d.name for d in ALL_TOOLS}
        assert names == expected_names

    def test_tools_have_descriptions(self, executor):
        tools = to_langchain_tools(executor)
        for tool in tools:
            assert tool.description
            assert len(tool.description) > 10

    def test_tools_have_args_schema(self, executor):
        tools = to_langchain_tools(executor)
        for tool in tools:
            assert tool.args_schema is not None

    @pytest.mark.asyncio
    async def test_tool_async_invoke(self, executor):
        tools = to_langchain_tools(executor)
        get_balance = next(t for t in tools if t.name == "blockclaw_get_balance")
        result = await get_balance.ainvoke({"chain": "solana"})
        assert "SOL" in result
