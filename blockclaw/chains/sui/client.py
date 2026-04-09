"""
Sui chain client implementation with real JSON-RPC calls.
Uses raw HTTP requests (no heavy SDK dependency).
"""
from __future__ import annotations

import logging

import requests

from blockclaw.errors import RPCError
from blockclaw.rpc.manager import RPCManager
from blockclaw.types import ChainId, TokenAmount, TransactionInfo, TransactionResult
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

    async def get_transaction(self, tx_hash: str) -> TransactionInfo:
        """Look up an on-chain Sui transaction block via sui_getTransactionBlock RPC."""
        data = self._rpc_request(
            "sui_getTransactionBlock",
            [tx_hash, {"showInput": True, "showEffects": True, "showBalanceChanges": True}],
        )

        result = data.get("result")
        if result is None:
            raise RPCError(f"Transaction not found: {tx_hash}")

        # Sender
        sender = result.get("transaction", {}).get("data", {}).get("sender", "")

        # Success status
        effects = result.get("effects", {})
        status = effects.get("status", {}).get("status", "")
        success = status == "success"

        # Recipient and amount: find positive balance change entry where address != sender
        balance_changes = result.get("balanceChanges", [])
        recipient = ""
        mist_amount = 0

        for change in balance_changes:
            owner_info = change.get("owner", {})
            address = owner_info.get("AddressOwner", "")
            raw_amount = int(change.get("amount", "0"))
            if address != sender and raw_amount > 0:
                recipient = address
                mist_amount = raw_amount
                break

        return TransactionInfo(
            tx_hash=tx_hash,
            chain=ChainId.SUI,
            sender=sender,
            recipient=recipient,
            amount=TokenAmount(amount=mist_amount, decimals=SUI_DECIMALS, symbol=SUI_SYMBOL),
            success=success,
            confirmations=0,  # Sui uses epochs/checkpoints, not confirmation counts
            finalized=False,
            raw_data=result,
        )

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
