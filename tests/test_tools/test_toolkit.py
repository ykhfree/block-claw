"""Tests for BlockClawToolkit."""
from __future__ import annotations

import pytest

from blockclaw.tools.toolkit import BlockClawToolkit
from blockclaw.tools.definitions import ALL_TOOLS
from blockclaw.types import ChainId
from blockclaw.wallet.manager import WalletManager
from blockclaw.wallet.software import SoftwareWallet


class TestBlockClawToolkit:
    @pytest.fixture
    def toolkit(self):
        return BlockClawToolkit(chains=["solana"])

    def test_init_default(self, toolkit):
        assert ChainId.SOLANA in toolkit.supported_chains

    def test_auto_creates_wallet(self, toolkit):
        wallets = toolkit.wallet_manager.list_wallets(ChainId.SOLANA)
        assert len(wallets) == 1

    def test_no_auto_wallet_when_provided(self):
        wm = WalletManager()
        wm.add_wallet(SoftwareWallet(chain=ChainId.SOLANA))
        toolkit = BlockClawToolkit(chains=["solana"], wallet_manager=wm)
        # Should not create additional wallets
        assert len(toolkit.wallet_manager.list_wallets(ChainId.SOLANA)) == 1

    def test_multi_chain_init(self):
        toolkit = BlockClawToolkit(chains=["solana", "ethereum", "base", "sui"])
        assert set(toolkit.supported_chains) == {
            ChainId.SOLANA, ChainId.ETHEREUM, ChainId.BASE, ChainId.SUI
        }

    def test_tool_definitions(self, toolkit):
        defs = toolkit.tool_definitions
        assert len(defs) == len(ALL_TOOLS)

    @pytest.mark.asyncio
    async def test_execute_get_balance(self, toolkit):
        result = await toolkit.execute("blockclaw_get_balance", chain="solana")
        assert "SOL" in result

    @pytest.mark.asyncio
    async def test_execute_create_wallet(self, toolkit):
        result = await toolkit.execute("blockclaw_create_wallet", chain="solana")
        assert "Created" in result
        # Now we have 2 wallets (auto-created + manually created)
        assert len(toolkit.wallet_manager.list_wallets(ChainId.SOLANA)) == 2

    @pytest.mark.asyncio
    async def test_execute_swap(self, toolkit):
        result = await toolkit.execute(
            "blockclaw_swap_token",
            chain="solana",
            from_token="SOL",
            to_token="USDC",
            amount=5.0,
        )
        assert "Swapped" in result

    def test_config_accessible(self, toolkit):
        assert toolkit.config is not None
        assert toolkit.config.default_chain == ChainId.SOLANA
