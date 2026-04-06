"""Tests for SuiChainClient with mocked RPC."""
from __future__ import annotations

from unittest.mock import patch

import pytest

from blockclaw.chains.sui.client import SuiChainClient, SUI_DECIMALS, SUI_SYMBOL
from blockclaw.types import ChainId, TokenAmount


class TestSuiChainClient:
    @pytest.fixture
    def client(self):
        return SuiChainClient()

    def test_chain_id(self, client):
        assert client.chain_id == ChainId.SUI

    @pytest.mark.asyncio
    async def test_get_balance(self, client):
        with patch.object(client, "_rpc_request") as mock_rpc:
            mock_rpc.return_value = {"result": {"totalBalance": "2500000000"}}
            result = await client.get_balance("0xSuiAddress")
            assert isinstance(result, TokenAmount)
            assert result.symbol == SUI_SYMBOL
            assert result.decimals == SUI_DECIMALS
            assert result.amount == 2_500_000_000
            assert result.human_readable == 2.5

    @pytest.mark.asyncio
    async def test_get_token_balance(self, client):
        with patch.object(client, "_rpc_request") as mock_rpc:
            mock_rpc.return_value = {"result": {"totalBalance": "100000"}}
            result = await client.get_token_balance("0xAddr", "0x2::token::TOKEN")
            assert isinstance(result, TokenAmount)
            assert result.amount == 100000

    @pytest.mark.asyncio
    async def test_get_token_balance_error(self, client):
        with patch.object(client, "_rpc_request", side_effect=Exception("not found")):
            result = await client.get_token_balance("0xAddr", "0xBadToken")
            assert result.amount == 0

    @pytest.mark.asyncio
    async def test_send_transaction_not_implemented(self, client):
        from tests.test_wallet.test_manager import FakeWallet

        wallet = FakeWallet(ChainId.SUI, "0xSender")
        amount = TokenAmount(amount=1_000_000_000, decimals=9, symbol="SUI")
        result = await client.send_transaction(wallet, "0xReceiver", amount)
        assert result.success is False
        assert "not yet implemented" in result.error

    @pytest.mark.asyncio
    async def test_swap_not_implemented(self, client):
        from tests.test_wallet.test_manager import FakeWallet

        wallet = FakeWallet(ChainId.SUI, "0xSender")
        amount = TokenAmount(amount=1_000_000_000, decimals=9, symbol="SUI")
        result = await client.swap(wallet, "SUI", "USDC", amount)
        assert result.success is False
