"""Tests for ChainRegistry."""
from __future__ import annotations

import pytest

from blockclaw.chains.registry import ChainRegistry
from blockclaw.errors import ChainNotSupportedError
from blockclaw.types import ChainId, TokenAmount, TransactionResult


class FakeChainClient:
    """Minimal chain client for testing."""

    def __init__(self, chain_id: ChainId):
        self._chain_id = chain_id
        self.instantiated = True

    @property
    def chain_id(self) -> ChainId:
        return self._chain_id

    async def get_balance(self, address, token="native"):
        return TokenAmount(amount=100, decimals=9, symbol="FAKE")

    async def get_token_balance(self, address, token_mint):
        return TokenAmount(amount=0, decimals=6, symbol="UNKNOWN")

    async def send_transaction(self, wallet, to, amount):
        return TransactionResult(success=True, tx_hash="fake_tx", chain=self._chain_id)

    async def swap(self, wallet, from_token, to_token, amount):
        return TransactionResult(success=True, tx_hash="fake_swap", chain=self._chain_id)


class TestChainRegistry:
    def test_register_and_get(self):
        reg = ChainRegistry()
        reg.register(ChainId.SOLANA, lambda: FakeChainClient(ChainId.SOLANA))
        client = reg.get(ChainId.SOLANA)
        assert client.chain_id == ChainId.SOLANA

    def test_lazy_instantiation(self):
        call_count = 0

        def factory():
            nonlocal call_count
            call_count += 1
            return FakeChainClient(ChainId.SOLANA)

        reg = ChainRegistry()
        reg.register(ChainId.SOLANA, factory)

        # Not instantiated until first get()
        assert call_count == 0
        assert ChainId.SOLANA in reg.supported_chains
        assert ChainId.SOLANA not in reg.active_chains

        reg.get(ChainId.SOLANA)
        assert call_count == 1
        assert ChainId.SOLANA in reg.active_chains

        # Second get() returns cached instance
        reg.get(ChainId.SOLANA)
        assert call_count == 1

    def test_get_unregistered_chain_raises(self):
        reg = ChainRegistry()
        with pytest.raises(ChainNotSupportedError):
            reg.get(ChainId.SUI)

    def test_supported_chains(self):
        reg = ChainRegistry()
        reg.register(ChainId.SOLANA, lambda: FakeChainClient(ChainId.SOLANA))
        reg.register(ChainId.ETHEREUM, lambda: FakeChainClient(ChainId.ETHEREUM))
        assert set(reg.supported_chains) == {ChainId.SOLANA, ChainId.ETHEREUM}

    def test_multiple_chains_independent(self):
        reg = ChainRegistry()
        reg.register(ChainId.SOLANA, lambda: FakeChainClient(ChainId.SOLANA))
        reg.register(ChainId.BASE, lambda: FakeChainClient(ChainId.BASE))

        sol = reg.get(ChainId.SOLANA)
        base = reg.get(ChainId.BASE)
        assert sol.chain_id == ChainId.SOLANA
        assert base.chain_id == ChainId.BASE
        assert sol is not base
