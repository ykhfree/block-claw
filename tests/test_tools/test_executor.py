"""Tests for ToolExecutor."""
from __future__ import annotations

import pytest

from blockclaw.chains.registry import ChainRegistry
from blockclaw.chains.solana.client import SolanaChainClient
from blockclaw.errors import ToolNotFoundError
from blockclaw.tools.executor import ToolExecutor
from blockclaw.types import ChainId
from blockclaw.wallet.manager import WalletManager
from blockclaw.wallet.software import SoftwareWallet


@pytest.fixture
def executor():
    """Create a ToolExecutor with Solana chain and a test wallet."""
    wm = WalletManager()
    wm.add_wallet(SoftwareWallet(chain=ChainId.SOLANA))

    reg = ChainRegistry()
    reg.register(ChainId.SOLANA, SolanaChainClient)

    return ToolExecutor(chain_registry=reg, wallet_manager=wm)


class TestToolExecutor:
    @pytest.mark.asyncio
    async def test_get_balance(self, executor):
        result = await executor.execute("blockclaw_get_balance", chain="solana")
        assert "SOL" in result
        assert "solana" in result

    @pytest.mark.asyncio
    async def test_get_balance_with_explicit_address(self, executor):
        result = await executor.execute(
            "blockclaw_get_balance", chain="solana", address="ExplicitAddr123"
        )
        assert "SOL" in result

    @pytest.mark.asyncio
    async def test_send_transaction(self, executor):
        result = await executor.execute(
            "blockclaw_send_transaction",
            chain="solana",
            to="ReceiverAddr",
            amount=1.5,
        )
        assert "Sent" in result
        assert "ReceiverAddr" in result

    @pytest.mark.asyncio
    async def test_swap_token(self, executor):
        result = await executor.execute(
            "blockclaw_swap_token",
            chain="solana",
            from_token="SOL",
            to_token="USDC",
            amount=10.0,
        )
        assert "Swapped" in result
        assert "SOL" in result
        assert "USDC" in result

    @pytest.mark.asyncio
    async def test_create_wallet(self, executor):
        result = await executor.execute("blockclaw_create_wallet", chain="solana")
        assert "Created" in result
        assert "solana" in result

    @pytest.mark.asyncio
    async def test_get_wallet_info(self, executor):
        result = await executor.execute("blockclaw_get_wallet_info", chain="solana")
        assert "solana" in result
        assert "software" in result

    @pytest.mark.asyncio
    async def test_get_wallet_info_no_wallet(self):
        wm = WalletManager()
        reg = ChainRegistry()
        reg.register(ChainId.SOLANA, SolanaChainClient)
        ex = ToolExecutor(chain_registry=reg, wallet_manager=wm)
        result = await ex.execute("blockclaw_get_wallet_info", chain="solana")
        assert "No wallet" in result

    @pytest.mark.asyncio
    async def test_unknown_tool_raises(self, executor):
        with pytest.raises(ToolNotFoundError):
            await executor.execute("nonexistent_tool", chain="solana")

    def test_available_tools(self, executor):
        tools = executor.available_tools
        assert "blockclaw_get_balance" in tools
        assert "blockclaw_send_transaction" in tools
        assert len(tools) == 5
