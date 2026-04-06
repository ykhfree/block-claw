"""Tests for TronChainClient with mocked tronpy."""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from blockclaw.chains.tron.client import TronChainClient, TRX_DECIMALS, TRX_SYMBOL
from blockclaw.types import ChainId, TokenAmount


class TestTronChainClient:
    @pytest.fixture
    def client(self):
        with patch("blockclaw.chains.tron.client.TronChainClient._create_client") as mock:
            mock.return_value = MagicMock()
            return TronChainClient()

    def test_chain_id(self, client):
        assert client.chain_id == ChainId.TRON

    @pytest.mark.asyncio
    async def test_get_balance(self, client):
        from decimal import Decimal

        client._client.get_account_balance.return_value = Decimal("100.5")
        result = await client.get_balance("TFakeAddress123")
        assert isinstance(result, TokenAmount)
        assert result.symbol == TRX_SYMBOL
        assert result.decimals == TRX_DECIMALS
        assert result.amount == 100_500_000  # 100.5 TRX in sun

    @pytest.mark.asyncio
    async def test_get_balance_new_account(self, client):
        client._client.get_account_balance.side_effect = Exception("account not found")
        result = await client.get_balance("TNewAddress")
        assert result.amount == 0
        assert result.symbol == TRX_SYMBOL

    @pytest.mark.asyncio
    async def test_get_token_balance_stub(self, client):
        result = await client.get_token_balance("TAddr", "TRC20Mint")
        assert isinstance(result, TokenAmount)
        assert result.amount == 0

    @pytest.mark.asyncio
    async def test_swap_not_implemented(self, client):
        from tests.test_wallet.test_manager import FakeWallet

        wallet = FakeWallet(ChainId.TRON, "TSender")
        amount = TokenAmount(amount=1_000_000, decimals=6, symbol="TRX")
        result = await client.swap(wallet, "TRX", "USDT", amount)
        assert result.success is False
        assert "not yet implemented" in result.error


class TestTronWalletCreation:
    def test_create_tron_wallet(self):
        from blockclaw.wallet.software import SoftwareWallet

        w = SoftwareWallet(chain=ChainId.TRON)
        addr = w.get_address()
        assert addr is not None
        assert addr.startswith("T")
        assert len(addr) == 34  # Tron base58check address length

    def test_tron_wallet_unique(self):
        from blockclaw.wallet.software import SoftwareWallet

        w1 = SoftwareWallet(chain=ChainId.TRON)
        w2 = SoftwareWallet(chain=ChainId.TRON)
        assert w1.get_address() != w2.get_address()

    def test_tron_sign_returns_private_key(self):
        from blockclaw.wallet.software import SoftwareWallet

        w = SoftwareWallet(chain=ChainId.TRON)
        result = w.sign_transaction(None)
        assert isinstance(result, str)
        assert len(result) == 64  # hex private key
