"""
Chain client protocol.
Defines the interface for interacting with any blockchain.
"""
from __future__ import annotations

from typing import Protocol, runtime_checkable

from blockclaw.types import ChainId, TokenAmount, TransactionInfo, TransactionResult
from blockclaw.wallet.base import BaseWallet


@runtime_checkable
class ChainClient(Protocol):
    """Protocol that all chain client implementations must satisfy."""

    @property
    def chain_id(self) -> ChainId:
        """The blockchain this client connects to."""
        ...

    async def get_balance(self, address: str, token: str = "native") -> TokenAmount:
        """Query the native or token balance for an address."""
        ...

    async def get_token_balance(self, address: str, token_mint: str) -> TokenAmount:
        """Query a specific token balance by mint/contract address."""
        ...

    async def send_transaction(
        self, wallet: BaseWallet, to: str, amount: TokenAmount
    ) -> TransactionResult:
        """Build, sign, and send a transfer transaction."""
        ...

    async def swap(
        self, wallet: BaseWallet, from_token: str, to_token: str, amount: TokenAmount
    ) -> TransactionResult:
        """Swap tokens via a DEX aggregator (Jupiter, Uniswap, etc.)."""
        ...

    async def get_transaction(self, tx_hash: str) -> TransactionInfo:
        """Look up an on-chain transaction by its hash/signature."""
        ...
