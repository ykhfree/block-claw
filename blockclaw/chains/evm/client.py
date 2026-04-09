"""
EVM chain client implementation with real RPC calls via web3.py.
Shared by Ethereum, Base, and other EVM-compatible chains.
"""
from __future__ import annotations

import logging

from blockclaw.errors import RPCError
from blockclaw.rpc.manager import RPCManager
from blockclaw.types import ChainId, TokenAmount, TransactionInfo, TransactionResult
from blockclaw.wallet.base import BaseWallet

logger = logging.getLogger(__name__)

# Native token metadata per EVM chain
_NATIVE_TOKENS: dict[ChainId, tuple[int, str]] = {
    ChainId.ETHEREUM: (18, "ETH"),
    ChainId.BASE: (18, "ETH"),
}

WEI_DECIMALS = 18


class EVMChainClient:
    """ChainClient implementation for EVM-compatible chains (Ethereum, Base, etc.)."""

    def __init__(self, chain_id: ChainId, rpc_manager: RPCManager | None = None):
        if chain_id not in _NATIVE_TOKENS:
            raise ValueError(f"Unsupported EVM chain: {chain_id}")
        self._chain_id = chain_id
        self._rpc = rpc_manager or RPCManager()
        self._rpc_url = self._rpc.get_url(chain_id)
        self._decimals, self._symbol = _NATIVE_TOKENS[chain_id]
        self._w3 = self._create_web3()

    def _create_web3(self):
        from web3 import Web3

        w3 = Web3(Web3.HTTPProvider(self._rpc_url))
        if not w3.is_connected():
            logger.warning("web3 not connected to %s (%s)", self._chain_id.value, self._rpc_url)
        return w3

    @property
    def chain_id(self) -> ChainId:
        return self._chain_id

    async def get_balance(self, address: str, token: str = "native") -> TokenAmount:
        """Query native ETH balance from the network."""
        if token != "native":
            return await self.get_token_balance(address, token)

        try:
            checksum = self._w3.to_checksum_address(address)
            balance_wei = self._w3.eth.get_balance(checksum)
            return TokenAmount(
                amount=balance_wei, decimals=self._decimals, symbol=self._symbol
            )
        except Exception as e:
            raise RPCError(f"Failed to get balance on {self._chain_id.value}: {e}") from e

    async def get_token_balance(self, address: str, token_mint: str) -> TokenAmount:
        """Query ERC-20 token balance."""
        # TODO: Implement ERC-20 balanceOf() contract call
        logger.info(
            "ERC-20 token balance query not yet implemented for %s on %s",
            token_mint, self._chain_id.value,
        )
        return TokenAmount(amount=0, decimals=18, symbol="UNKNOWN")

    async def send_transaction(
        self, wallet: BaseWallet, to: str, amount: TokenAmount
    ) -> TransactionResult:
        """Build, sign, and send an ETH transfer transaction."""
        try:
            from_address = self._w3.to_checksum_address(wallet.get_address())
            to_address = self._w3.to_checksum_address(to)

            # Build transaction
            nonce = self._w3.eth.get_transaction_count(from_address)
            gas_price = self._w3.eth.gas_price

            tx = {
                "nonce": nonce,
                "to": to_address,
                "value": amount.amount,
                "gas": 21000,  # Standard ETH transfer gas
                "gasPrice": gas_price,
            }

            # Sign with wallet's private key
            private_key_hex = wallet.sign_transaction(tx)
            signed_tx = self._w3.eth.account.sign_transaction(tx, private_key_hex)

            # Send
            tx_hash = self._w3.eth.send_raw_transaction(signed_tx.raw_transaction)
            tx_hash_hex = tx_hash.hex()

            logger.info("EVM transaction sent on %s: %s", self._chain_id.value, tx_hash_hex)

            # Wait for receipt
            receipt = self._w3.eth.wait_for_transaction_receipt(tx_hash, timeout=60)
            success = receipt["status"] == 1

            return TransactionResult(
                success=success,
                tx_hash=tx_hash_hex,
                chain=self._chain_id,
            )

        except Exception as e:
            logger.error("EVM transaction failed on %s: %s", self._chain_id.value, e)
            return TransactionResult(
                success=False,
                tx_hash=None,
                chain=self._chain_id,
                error=str(e),
            )

    async def get_transaction(self, tx_hash: str) -> TransactionInfo:
        """Look up an on-chain transaction by its hash via web3.py."""
        try:
            tx = self._w3.eth.get_transaction(tx_hash)
            if tx is None:
                raise RPCError(f"Transaction not found: {tx_hash}")

            receipt = self._w3.eth.get_transaction_receipt(tx_hash)
            current_block = self._w3.eth.block_number
            tx_block = receipt["blockNumber"]
            confirmations = current_block - tx_block

            # EVM standard: >= 12 confirmations = finalized
            finalized = confirmations >= 12
            success = receipt["status"] == 1

            return TransactionInfo(
                tx_hash=tx_hash,
                chain=self._chain_id,
                sender=tx["from"],
                recipient=tx["to"] or "",
                amount=TokenAmount(
                    amount=tx["value"], decimals=self._decimals, symbol=self._symbol
                ),
                success=success,
                confirmations=confirmations,
                finalized=finalized,
                raw_data={"tx": dict(tx), "receipt": dict(receipt)},
            )
        except RPCError:
            raise
        except Exception as e:
            raise RPCError(
                f"Failed to get transaction {tx_hash} on {self._chain_id.value}: {e}"
            ) from e

    async def swap(
        self, wallet: BaseWallet, from_token: str, to_token: str, amount: TokenAmount
    ) -> TransactionResult:
        """Swap tokens via Uniswap or other DEX."""
        # TODO: Integrate Uniswap/1inch API
        logger.info(
            "Swap not yet implemented on %s: %s %s -> %s",
            self._chain_id.value, amount, from_token, to_token,
        )
        return TransactionResult(
            success=False,
            tx_hash=None,
            chain=self._chain_id,
            error="Swap not yet implemented. Uniswap/1inch integration pending.",
        )
