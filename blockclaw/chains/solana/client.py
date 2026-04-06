"""
Solana chain client implementation.
"""
from __future__ import annotations

import logging

from blockclaw.rpc.manager import RPCManager
from blockclaw.types import ChainId, TokenAmount, TransactionResult
from blockclaw.wallet.base import BaseWallet

logger = logging.getLogger(__name__)

# Solana native token constants
SOL_DECIMALS = 9
SOL_SYMBOL = "SOL"


class SolanaChainClient:
    """ChainClient implementation for Solana."""

    def __init__(self, rpc_manager: RPCManager | None = None):
        self._rpc = rpc_manager or RPCManager()
        self._rpc_url = self._rpc.get_url(ChainId.SOLANA)

    @property
    def chain_id(self) -> ChainId:
        return ChainId.SOLANA

    async def get_balance(self, address: str, token: str = "native") -> TokenAmount:
        """Query SOL balance for an address."""
        # TODO: Replace with real RPC call: POST getBalance
        logger.info("Querying balance for %s on Solana", address)
        return TokenAmount(amount=1_230_000_000, decimals=SOL_DECIMALS, symbol=SOL_SYMBOL)

    async def get_token_balance(self, address: str, token_mint: str) -> TokenAmount:
        """Query SPL token balance."""
        # TODO: Replace with real RPC call: POST getTokenAccountsByOwner
        logger.info("Querying token %s balance for %s", token_mint, address)
        return TokenAmount(amount=0, decimals=6, symbol="UNKNOWN")

    async def send_transaction(
        self, wallet: BaseWallet, to: str, amount: TokenAmount
    ) -> TransactionResult:
        """Send SOL or SPL tokens."""
        logger.info("Sending %s to %s on Solana", amount, to)
        # TODO: Build SystemProgram.transfer instruction, sign with wallet, send via RPC
        return TransactionResult(
            success=True,
            tx_hash="mock_solana_tx_hash",
            chain=ChainId.SOLANA,
        )

    async def swap(
        self, wallet: BaseWallet, from_token: str, to_token: str, amount: TokenAmount
    ) -> TransactionResult:
        """Swap tokens via Jupiter aggregator."""
        logger.info("Swapping %s %s -> %s on Solana", amount, from_token, to_token)
        # TODO: Integrate Jupiter API for route + swap
        return TransactionResult(
            success=True,
            tx_hash="mock_jupiter_swap_tx",
            chain=ChainId.SOLANA,
        )
