"""
Solana chain client implementation with real Devnet/Mainnet RPC calls.
"""
from __future__ import annotations

import base64
import logging

import requests

from blockclaw.errors import RPCError
from blockclaw.rpc.manager import RPCManager
from blockclaw.types import ChainId, TokenAmount, TransactionInfo, TransactionResult
from blockclaw.wallet.base import BaseWallet

logger = logging.getLogger(__name__)

SOL_DECIMALS = 9
SOL_SYMBOL = "SOL"


class SolanaChainClient:
    """ChainClient implementation for Solana with real RPC calls."""

    def __init__(self, rpc_manager: RPCManager | None = None):
        self._rpc = rpc_manager or RPCManager()
        self._rpc_url = self._rpc.get_url(ChainId.SOLANA)

    @property
    def chain_id(self) -> ChainId:
        return ChainId.SOLANA

    # ------------------------------------------------------------------
    # RPC helper
    # ------------------------------------------------------------------

    def _rpc_request(self, method: str, params: list | None = None) -> dict:
        """Send a JSON-RPC request to the Solana RPC endpoint."""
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
                raise RPCError(f"RPC error: {data['error']}")
            return data
        except requests.RequestException as e:
            raise RPCError(f"RPC request failed: {e}") from e

    # ------------------------------------------------------------------
    # Balance queries
    # ------------------------------------------------------------------

    async def get_balance(self, address: str, token: str = "native") -> TokenAmount:
        """Query real SOL balance from the network."""
        if token != "native":
            return await self.get_token_balance(address, token)

        data = self._rpc_request("getBalance", [address])
        lamports = data["result"]["value"]
        return TokenAmount(amount=lamports, decimals=SOL_DECIMALS, symbol=SOL_SYMBOL)

    async def get_token_balance(self, address: str, token_mint: str) -> TokenAmount:
        """Query SPL token balance."""
        # TODO: Implement getTokenAccountsByOwner RPC call
        logger.info("SPL token balance query not yet implemented for %s", token_mint)
        return TokenAmount(amount=0, decimals=6, symbol="UNKNOWN")

    # ------------------------------------------------------------------
    # Airdrop (Devnet only)
    # ------------------------------------------------------------------

    async def request_airdrop(self, address: str, amount_sol: float = 1.0) -> str:
        """Request SOL airdrop on Devnet. Returns transaction signature."""
        lamports = int(amount_sol * 10**SOL_DECIMALS)
        data = self._rpc_request("requestAirdrop", [address, lamports])
        signature = data["result"]
        logger.info("Airdrop requested: %s SOL to %s (sig: %s)", amount_sol, address, signature)

        # Wait for confirmation
        await self._confirm_transaction(signature)
        return signature

    # ------------------------------------------------------------------
    # Transactions
    # ------------------------------------------------------------------

    async def send_transaction(
        self, wallet: BaseWallet, to: str, amount: TokenAmount
    ) -> TransactionResult:
        """Build, sign, and send a SOL transfer transaction."""
        from solders.hash import Hash
        from solders.message import MessageV0
        from solders.pubkey import Pubkey
        from solders.system_program import TransferParams, transfer

        try:
            sender = Pubkey.from_string(wallet.get_address())
            receiver = Pubkey.from_string(to)

            # Build transfer instruction
            ix = transfer(TransferParams(
                from_pubkey=sender, to_pubkey=receiver, lamports=amount.amount,
            ))

            # Get recent blockhash
            blockhash_data = self._rpc_request("getLatestBlockhash")
            blockhash_str = blockhash_data["result"]["value"]["blockhash"]
            blockhash = Hash.from_string(blockhash_str)

            # Build message and transaction
            msg = MessageV0.try_compile(
                payer=sender,
                instructions=[ix],
                address_lookup_table_accounts=[],
                recent_blockhash=blockhash,
            )

            # Sign with wallet's keypair
            signed_tx = wallet.sign_transaction(msg)

            # Serialize and send
            tx_bytes = bytes(signed_tx)
            tx_base64 = base64.b64encode(tx_bytes).decode("ascii")

            send_data = self._rpc_request(
                "sendTransaction",
                [tx_base64, {"encoding": "base64"}],
            )
            tx_hash = send_data["result"]

            logger.info("Transaction sent: %s", tx_hash)

            # Wait for confirmation
            await self._confirm_transaction(tx_hash)

            return TransactionResult(
                success=True,
                tx_hash=tx_hash,
                chain=ChainId.SOLANA,
            )

        except Exception as e:
            logger.error("Transaction failed: %s", e)
            return TransactionResult(
                success=False,
                tx_hash=None,
                chain=ChainId.SOLANA,
                error=str(e),
            )

    async def swap(
        self, wallet: BaseWallet, from_token: str, to_token: str, amount: TokenAmount
    ) -> TransactionResult:
        """Swap tokens via Jupiter aggregator."""
        # TODO: Integrate Jupiter API
        logger.info("Swap not yet implemented: %s %s -> %s", amount, from_token, to_token)
        return TransactionResult(
            success=False,
            tx_hash=None,
            chain=ChainId.SOLANA,
            error="Swap not yet implemented. Jupiter API integration pending.",
        )

    async def get_transaction(self, tx_hash: str) -> TransactionInfo:
        """Look up an on-chain transaction by its signature using getTransaction RPC."""
        data = self._rpc_request(
            "getTransaction",
            [tx_hash, {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 0}],
        )

        result = data.get("result")
        if result is None:
            raise RPCError(f"Transaction not found: {tx_hash}")

        meta = result.get("meta", {})
        message = result.get("transaction", {}).get("message", {})
        account_keys = message.get("accountKeys", [])
        instructions = message.get("instructions", [])

        # Determine success: err is None means success
        success = meta.get("err") is None

        # Extract sender and recipient from parsed transfer instruction
        sender = ""
        recipient = ""
        lamports = 0

        for ix in instructions:
            parsed = ix.get("parsed", {})
            if isinstance(parsed, dict) and parsed.get("type") == "transfer":
                info = parsed.get("info", {})
                sender = info.get("source", "")
                recipient = info.get("destination", "")
                lamports = info.get("lamports", 0)
                break

        # Fallback sender: first signer in accountKeys
        if not sender and account_keys:
            first = account_keys[0]
            sender = first.get("pubkey", "") if isinstance(first, dict) else str(first)

        return TransactionInfo(
            tx_hash=tx_hash,
            chain=ChainId.SOLANA,
            sender=sender,
            recipient=recipient,
            amount=TokenAmount(amount=lamports, decimals=SOL_DECIMALS, symbol=SOL_SYMBOL),
            success=success,
            confirmations=0,  # Solana uses slots/commitment, not confirmation counts
            finalized=False,
            raw_data=result,
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _confirm_transaction(self, signature: str, max_retries: int = 30) -> bool:
        """Poll for transaction confirmation."""
        import time

        for _ in range(max_retries):
            try:
                data = self._rpc_request(
                    "getSignatureStatuses",
                    [[signature], {"searchTransactionHistory": True}],
                )
                statuses = data["result"]["value"]
                if statuses and statuses[0] is not None:
                    status = statuses[0]
                    if status.get("confirmationStatus") in ("confirmed", "finalized"):
                        return True
                    if status.get("err"):
                        raise RPCError(f"Transaction failed: {status['err']}")
            except RPCError:
                raise
            except Exception:
                pass
            time.sleep(1)

        logger.warning("Transaction confirmation timed out: %s", signature)
        return False
