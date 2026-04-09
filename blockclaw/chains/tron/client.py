"""
Tron chain client implementation.
Uses tronpy for RPC communication with Nile (testnet) or Mainnet.
"""
from __future__ import annotations

import logging

from blockclaw.errors import RPCError
from blockclaw.rpc.manager import RPCManager
from blockclaw.types import ChainId, TokenAmount, TransactionInfo, TransactionResult
from blockclaw.wallet.base import BaseWallet

logger = logging.getLogger(__name__)

TRX_DECIMALS = 6
TRX_SYMBOL = "TRX"

# sun is the smallest unit of TRX (1 TRX = 1_000_000 sun)
SUN_PER_TRX = 10**TRX_DECIMALS


class TronChainClient:
    """ChainClient implementation for Tron."""

    def __init__(self, rpc_manager: RPCManager | None = None):
        self._rpc = rpc_manager or RPCManager()
        self._rpc_url = self._rpc.get_url(ChainId.TRON)
        self._client = self._create_client()

    def _create_client(self):
        from tronpy import Tron
        from tronpy.providers import HTTPProvider

        # Determine network from RPC URL
        if "nile" in self._rpc_url:
            return Tron(provider=HTTPProvider(self._rpc_url), network="nile")
        elif "shasta" in self._rpc_url:
            return Tron(provider=HTTPProvider(self._rpc_url), network="shasta")
        else:
            return Tron(provider=HTTPProvider(self._rpc_url))

    @property
    def chain_id(self) -> ChainId:
        return ChainId.TRON

    async def get_balance(self, address: str, token: str = "native") -> TokenAmount:
        """Query TRX balance for an address."""
        if token != "native":
            return await self.get_token_balance(address, token)

        try:
            balance_sun = self._client.get_account_balance(address)
            # get_account_balance returns TRX as Decimal, convert to sun (int)
            balance_sun_int = int(balance_sun * SUN_PER_TRX)
            return TokenAmount(
                amount=balance_sun_int, decimals=TRX_DECIMALS, symbol=TRX_SYMBOL
            )
        except Exception as e:
            # New accounts with 0 balance may raise an exception
            if "account not found" in str(e).lower():
                return TokenAmount(amount=0, decimals=TRX_DECIMALS, symbol=TRX_SYMBOL)
            raise RPCError(f"Failed to get TRX balance: {e}") from e

    async def get_token_balance(self, address: str, token_mint: str) -> TokenAmount:
        """Query TRC-20 token balance."""
        # TODO: Implement TRC-20 balanceOf via contract call
        logger.info("TRC-20 token balance query not yet implemented for %s", token_mint)
        return TokenAmount(amount=0, decimals=6, symbol="UNKNOWN")

    async def send_transaction(
        self, wallet: BaseWallet, to: str, amount: TokenAmount
    ) -> TransactionResult:
        """Send TRX to another address."""
        try:
            from tronpy.keys import PrivateKey

            # Build transfer transaction
            txn = (
                self._client.trx.transfer(wallet.get_address(), to, amount.amount)
                .memo("BlockClaw transfer")
                .build()
            )

            # Sign with wallet's private key
            private_key_hex = wallet.sign_transaction(None)  # Returns raw private key for Tron
            priv_key = PrivateKey(bytes.fromhex(private_key_hex))
            txn_signed = txn.sign(priv_key)

            # Broadcast
            result = txn_signed.broadcast()
            tx_hash = result.get("txid", "")

            logger.info("TRX transaction sent: %s", tx_hash)

            # Wait for confirmation
            if tx_hash:
                result_info = txn_signed.wait()
                success = result_info.get("receipt", {}).get("result", "") == "SUCCESS"
            else:
                success = False

            return TransactionResult(
                success=success,
                tx_hash=tx_hash,
                chain=ChainId.TRON,
            )

        except Exception as e:
            logger.error("TRX transaction failed: %s", e)
            return TransactionResult(
                success=False,
                tx_hash=None,
                chain=ChainId.TRON,
                error=str(e),
            )

    async def get_transaction(self, tx_hash: str) -> TransactionInfo:
        """Look up an on-chain Tron transaction by its ID via tronpy."""
        try:
            tx = self._client.get_transaction(tx_hash)
        except Exception as e:
            raise RPCError(f"Failed to get Tron transaction {tx_hash}: {e}") from e

        # Extract contract call result status
        ret = tx.get("ret", [{}])
        success = ret[0].get("contractRet") == "SUCCESS" if ret else False

        # Extract transfer info from raw_data contract params
        contract = tx.get("raw_data", {}).get("contract", [{}])
        value = contract[0].get("parameter", {}).get("value", {}) if contract else {}
        sender = value.get("owner_address", "")
        recipient = value.get("to_address", "")
        amount_sun = value.get("amount", 0)

        return TransactionInfo(
            tx_hash=tx_hash,
            chain=ChainId.TRON,
            sender=sender,
            recipient=recipient,
            amount=TokenAmount(amount=amount_sun, decimals=TRX_DECIMALS, symbol=TRX_SYMBOL),
            success=success,
            confirmations=0,  # Tron uses DPOS; confirmation count not directly in tx data
            finalized=False,
            raw_data=tx,
        )

    async def swap(
        self, wallet: BaseWallet, from_token: str, to_token: str, amount: TokenAmount
    ) -> TransactionResult:
        """Swap tokens on Tron DEX."""
        # TODO: Integrate SunSwap or JustSwap
        logger.info("Swap not yet implemented on Tron: %s %s -> %s", amount, from_token, to_token)
        return TransactionResult(
            success=False,
            tx_hash=None,
            chain=ChainId.TRON,
            error="Swap not yet implemented. SunSwap integration pending.",
        )
