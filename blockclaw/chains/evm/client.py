"""
EVM chain client implementation.
Shared by Ethereum, Base, and other EVM-compatible chains.
"""
from __future__ import annotations

import logging

from blockclaw.rpc.manager import RPCManager
from blockclaw.types import ChainId, TokenAmount, TransactionResult
from blockclaw.wallet.base import BaseWallet

logger = logging.getLogger(__name__)

# Native token metadata per EVM chain
_NATIVE_TOKENS: dict[ChainId, tuple[int, str]] = {
    ChainId.ETHEREUM: (18, "ETH"),
    ChainId.BASE: (18, "ETH"),
}


class EVMChainClient:
    """ChainClient implementation for EVM-compatible chains (Ethereum, Base, etc.)."""

    def __init__(self, chain_id: ChainId, rpc_manager: RPCManager | None = None):
        if chain_id not in _NATIVE_TOKENS:
            raise ValueError(f"Unsupported EVM chain: {chain_id}")
        self._chain_id = chain_id
        self._rpc = rpc_manager or RPCManager()
        self._rpc_url = self._rpc.get_url(chain_id)
        self._decimals, self._symbol = _NATIVE_TOKENS[chain_id]

    @property
    def chain_id(self) -> ChainId:
        return self._chain_id

    async def get_balance(self, address: str, token: str = "native") -> TokenAmount:
        """Query native ETH balance."""
        # TODO: Replace with web3.eth.get_balance()
        logger.info("Querying balance for %s on %s", address, self._chain_id.value)
        return TokenAmount(amount=0, decimals=self._decimals, symbol=self._symbol)

    async def get_token_balance(self, address: str, token_mint: str) -> TokenAmount:
        """Query ERC-20 token balance."""
        # TODO: Replace with ERC-20 balanceOf() call
        logger.info("Querying token %s for %s on %s", token_mint, address, self._chain_id.value)
        return TokenAmount(amount=0, decimals=18, symbol="UNKNOWN")

    async def send_transaction(
        self, wallet: BaseWallet, to: str, amount: TokenAmount
    ) -> TransactionResult:
        """Send ETH or ERC-20 tokens."""
        logger.info("Sending %s to %s on %s", amount, to, self._chain_id.value)
        # TODO: Build transaction, sign with wallet, send via web3
        return TransactionResult(
            success=True,
            tx_hash="mock_evm_tx_hash",
            chain=self._chain_id,
        )

    async def swap(
        self, wallet: BaseWallet, from_token: str, to_token: str, amount: TokenAmount
    ) -> TransactionResult:
        """Swap tokens via Uniswap or other DEX."""
        logger.info(
            "Swapping %s %s -> %s on %s", amount, from_token, to_token, self._chain_id.value
        )
        # TODO: Integrate Uniswap/1inch API
        return TransactionResult(
            success=True,
            tx_hash="mock_evm_swap_tx",
            chain=self._chain_id,
        )
