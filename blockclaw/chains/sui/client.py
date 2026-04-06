"""
Sui chain client implementation.
"""
from __future__ import annotations

import logging

from blockclaw.rpc.manager import RPCManager
from blockclaw.types import ChainId, TokenAmount, TransactionResult
from blockclaw.wallet.base import BaseWallet

logger = logging.getLogger(__name__)

SUI_DECIMALS = 9
SUI_SYMBOL = "SUI"


class SuiChainClient:
    """ChainClient implementation for Sui."""

    def __init__(self, rpc_manager: RPCManager | None = None):
        self._rpc = rpc_manager or RPCManager()
        self._rpc_url = self._rpc.get_url(ChainId.SUI)

    @property
    def chain_id(self) -> ChainId:
        return ChainId.SUI

    async def get_balance(self, address: str, token: str = "native") -> TokenAmount:
        """Query SUI balance."""
        # TODO: Replace with Sui JSON-RPC call
        logger.info("Querying balance for %s on Sui", address)
        return TokenAmount(amount=0, decimals=SUI_DECIMALS, symbol=SUI_SYMBOL)

    async def get_token_balance(self, address: str, token_mint: str) -> TokenAmount:
        """Query Sui coin balance by type."""
        logger.info("Querying token %s for %s on Sui", token_mint, address)
        return TokenAmount(amount=0, decimals=SUI_DECIMALS, symbol="UNKNOWN")

    async def send_transaction(
        self, wallet: BaseWallet, to: str, amount: TokenAmount
    ) -> TransactionResult:
        """Send SUI tokens."""
        logger.info("Sending %s to %s on Sui", amount, to)
        # TODO: Build and sign Sui transaction
        return TransactionResult(
            success=True,
            tx_hash="mock_sui_tx_hash",
            chain=ChainId.SUI,
        )

    async def swap(
        self, wallet: BaseWallet, from_token: str, to_token: str, amount: TokenAmount
    ) -> TransactionResult:
        """Swap tokens on Sui DEX."""
        logger.info("Swapping %s %s -> %s on Sui", amount, from_token, to_token)
        # TODO: Integrate Sui DEX aggregator
        return TransactionResult(
            success=True,
            tx_hash="mock_sui_swap_tx",
            chain=ChainId.SUI,
        )
