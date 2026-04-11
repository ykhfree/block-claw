"""Tests for BlockClawToolkit."""
from __future__ import annotations

from unittest.mock import patch

import pytest

from blockclaw.config import BlockClawConfig
from blockclaw.tools.definitions import ALL_TOOLS
from blockclaw.tools.toolkit import BlockClawToolkit
from blockclaw.types import ChainId
from blockclaw.wallet.manager import WalletManager
from blockclaw.wallet.software import SoftwareWallet

_BALANCE_RESP = {"result": {"value": 1_230_000_000}}


class TestBlockClawToolkit:
    @pytest.fixture
    def toolkit(self):
        # Use _env_file=None to prevent loading .env placeholder values in tests
        config = BlockClawConfig(_env_file=None)
        return BlockClawToolkit(chains=["solana"], config=config)

    def test_init_default(self, toolkit):
        assert ChainId.SOLANA in toolkit.supported_chains

    def test_auto_creates_wallet(self, toolkit):
        wallets = toolkit.wallet_manager.list_wallets(ChainId.SOLANA)
        assert len(wallets) == 1

    def test_no_auto_wallet_when_provided(self):
        wm = WalletManager()
        wm.add_wallet(SoftwareWallet(chain=ChainId.SOLANA))
        config = BlockClawConfig(_env_file=None)
        toolkit = BlockClawToolkit(chains=["solana"], wallet_manager=wm, config=config)
        assert len(toolkit.wallet_manager.list_wallets(ChainId.SOLANA)) == 1

    def test_multi_chain_init(self):
        config = BlockClawConfig(_env_file=None)
        chains = ["solana", "ethereum", "base", "sui", "tron"]
        toolkit = BlockClawToolkit(chains=chains, config=config)
        assert set(toolkit.supported_chains) == {
            ChainId.SOLANA, ChainId.ETHEREUM, ChainId.BASE, ChainId.SUI, ChainId.TRON
        }

    def test_tool_definitions(self, toolkit):
        defs = toolkit.tool_definitions
        assert len(defs) == len(ALL_TOOLS)

    @pytest.mark.asyncio
    async def test_execute_get_balance(self, toolkit):
        client = toolkit.chain_registry.get(ChainId.SOLANA)
        with patch.object(client, "_rpc_request", return_value=_BALANCE_RESP):
            result = await toolkit.execute("blockclaw_get_balance", chain="solana")
            assert "SOL" in result

    @pytest.mark.asyncio
    async def test_execute_create_wallet(self, toolkit):
        result = await toolkit.execute("blockclaw_create_wallet", chain="solana")
        assert "Created" in result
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
        # Swap is not yet implemented
        assert "failed" in result.lower() or "not yet" in result.lower()

    def test_config_accessible(self, toolkit):
        assert toolkit.config is not None
        assert toolkit.config.default_chain == ChainId.SOLANA


class TestWalletBootstrapFromConfig:
    def test_auto_create_wallet_passes_solana_private_key(self):
        """Config's solana_private_key should be passed to SoftwareWallet."""
        from unittest.mock import patch
        config = BlockClawConfig(
            _env_file=None,
            solana_private_key="test_solana_key_abc",
            enabled_chains=[ChainId.SOLANA],
        )
        with patch("blockclaw.tools.toolkit.SoftwareWallet") as mock_wallet:
            mock_wallet.return_value.chain = ChainId.SOLANA
            mock_wallet.return_value.get_address.return_value = "SolAddr"
            BlockClawToolkit(chains=["solana"], config=config)
            mock_wallet.assert_called_with(chain=ChainId.SOLANA, private_key="test_solana_key_abc")

    def test_auto_create_wallet_passes_evm_private_key(self):
        """Config's evm_private_key should be passed for Ethereum."""
        from unittest.mock import patch
        config = BlockClawConfig(
            _env_file=None,
            evm_private_key="test_evm_key_xyz",
            enabled_chains=[ChainId.ETHEREUM],
        )
        with patch("blockclaw.tools.toolkit.SoftwareWallet") as mock_wallet:
            mock_wallet.return_value.chain = ChainId.ETHEREUM
            mock_wallet.return_value.get_address.return_value = "0xAddr"
            BlockClawToolkit(chains=["ethereum"], config=config)
            mock_wallet.assert_called_with(chain=ChainId.ETHEREUM, private_key="test_evm_key_xyz")

    def test_auto_create_wallet_no_key_passes_none(self):
        """Without config key, private_key=None (random wallet generation)."""
        from unittest.mock import patch
        config = BlockClawConfig(_env_file=None, enabled_chains=[ChainId.SOLANA])
        with patch("blockclaw.tools.toolkit.SoftwareWallet") as mock_wallet:
            mock_wallet.return_value.chain = ChainId.SOLANA
            mock_wallet.return_value.get_address.return_value = "Addr"
            BlockClawToolkit(chains=["solana"], config=config)
            mock_wallet.assert_called_with(chain=ChainId.SOLANA, private_key=None)

    def test_config_has_tron_and_sui_key_fields(self):
        """BlockClawConfig should have tron_private_key and sui_private_key fields."""
        config = BlockClawConfig(_env_file=None)
        assert hasattr(config, "tron_private_key")
        assert hasattr(config, "sui_private_key")
        assert config.tron_private_key is None
        assert config.sui_private_key is None
