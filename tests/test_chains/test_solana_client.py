"""Tests for SolanaChainClient."""
from __future__ import annotations

import pytest

from blockclaw.chains.solana.client import SolanaChainClient
from blockclaw.types import ChainId, TokenAmount


class TestSolanaChainClient:
    @pytest.fixture
    def client(self):
        return SolanaChainClient()

    def test_chain_id(self, client):
        assert client.chain_id == ChainId.SOLANA

    @pytest.mark.asyncio
    async def test_get_balance(self, client):
        result = await client.get_balance("FakeAddress123")
        assert isinstance(result, TokenAmount)
        assert result.symbol == "SOL"
        assert result.decimals == 9
        assert result.human_readable > 0

    @pytest.mark.asyncio
    async def test_get_token_balance(self, client):
        result = await client.get_token_balance("FakeAddress123", "TokenMint456")
        assert isinstance(result, TokenAmount)

    @pytest.mark.asyncio
    async def test_send_transaction(self, client):
        from tests.test_wallet.test_manager import FakeWallet

        wallet = FakeWallet(ChainId.SOLANA, "sender_addr")
        amount = TokenAmount(amount=1_000_000_000, decimals=9, symbol="SOL")
        result = await client.send_transaction(wallet, "receiver_addr", amount)
        assert result.success is True
        assert result.chain == ChainId.SOLANA
        assert result.tx_hash is not None

    @pytest.mark.asyncio
    async def test_swap(self, client):
        from tests.test_wallet.test_manager import FakeWallet

        wallet = FakeWallet(ChainId.SOLANA, "sender_addr")
        amount = TokenAmount(amount=1_000_000_000, decimals=9, symbol="SOL")
        result = await client.swap(wallet, "SOL", "USDC", amount)
        assert result.success is True
        assert result.chain == ChainId.SOLANA
