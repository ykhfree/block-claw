"""
Sui chain client implementation with real JSON-RPC calls.
Uses raw HTTP requests (no heavy SDK dependency).
"""
from __future__ import annotations

import logging

import requests

from blockclaw.errors import RPCError
from blockclaw.rpc.manager import RPCManager
from blockclaw.types import ChainId, TokenAmount, TransactionResult
from blockclaw.wallet.base import BaseWallet

logger = logging.getLogger(__name__)

SUI_DECIMALS = 9
SUI_SYMBOL = "SUI"
MIST_PER_SUI = 10**SUI_DECIMALS


class SuiChainClient:
    """ChainClient implementation for Sui with real RPC calls."""

    def __init__(self, rpc_manager: RPCManager | None = None):
        self._rpc = rpc_manager or RPCManager()
        self._rpc_url = self._rpc.get_url(ChainId.SUI)

    @property
    def chain_id(self) -> ChainId:
        return ChainId.SUI

    def _rpc_request(self, method: str, params: list | None = None) -> dict:
        """Send a JSON-RPC request to the Sui RPC endpoint."""
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": method,
            "params": params or [],
        }
        try:
            resp = requests.post(self._rpc_url, json=payload, timeout=30)
            resp.raise_for_status()
            data = resp.json()
            if "error" in data:
                raise RPCError(f"Sui RPC error: {data['error']}")
            return data
        except requests.RequestException as e:
            raise RPCError(f"Sui RPC request failed: {e}") from e

    async def get_balance(self, address: str, token: str = "native") -> TokenAmount:
        """Query SUI balance from the network."""
        if token != "native":
            return await self.get_token_balance(address, token)

        try:
            data = self._rpc_request("suix_getBalance", [address, "0x2::sui::SUI"])
            total_balance = int(data["result"]["totalBalance"])
            return TokenAmount(
                amount=total_balance, decimals=SUI_DECIMALS, symbol=SUI_SYMBOL
            )
        except RPCError:
            raise
        except Exception as e:
            # New accounts may not exist on-chain yet
            if "not found" in str(e).lower() or total_balance == 0:
                return TokenAmount(amount=0, decimals=SUI_DECIMALS, symbol=SUI_SYMBOL)
            raise RPCError(f"Failed to get SUI balance: {e}") from e

    async def get_token_balance(self, address: str, token_mint: str) -> TokenAmount:
        """Query Sui coin balance by type."""
        try:
            data = self._rpc_request("suix_getBalance", [address, token_mint])
            total_balance = int(data["result"]["totalBalance"])
            return TokenAmount(
                amount=total_balance, decimals=SUI_DECIMALS, symbol="UNKNOWN"
            )
        except Exception:
            return TokenAmount(amount=0, decimals=SUI_DECIMALS, symbol="UNKNOWN")

    async def send_transaction(
        self, wallet: BaseWallet, to: str, amount: TokenAmount
    ) -> TransactionResult:
        """Send SUI tokens."""
        # TODO: Implement Sui programmable transaction block
        logger.info("Sending %s to %s on Sui", amount, to)
        return TransactionResult(
            success=False,
            tx_hash=None,
            chain=ChainId.SUI,
            error="Sui transaction sending not yet implemented.",
        )

    async def swap(
        self, wallet: BaseWallet, from_token: str, to_token: str, amount: TokenAmount
    ) -> TransactionResult:
        """Swap tokens on Sui DEX."""
        logger.info("Swap not yet implemented on Sui: %s %s -> %s", amount, from_token, to_token)
        return TransactionResult(
            success=False,
            tx_hash=None,
            chain=ChainId.SUI,
            error="Swap not yet implemented on Sui.",
        )
