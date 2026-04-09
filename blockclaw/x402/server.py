"""
x402 server-side verification — framework-agnostic library.

Provides :class:`X402Verifier` which returns pure data (no HTTP framework
dependency).  Any web framework (FastAPI, Flask, Django, ...) can wrap the
returned :class:`X402ChallengeResponse` and :class:`VerificationResult` into
its own HTTP response type.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from blockclaw.chains.registry import ChainRegistry
from blockclaw.errors import ChainNotSupportedError, X402VerificationError
from blockclaw.rpc.manager import RPCManager
from blockclaw.types import ChainId, Network, TokenAmount
from blockclaw.x402.types import VerificationResult, X402ChallengeResponse, X402PaymentReceipt

logger = logging.getLogger(__name__)


class X402Verifier:
    """Server-side x402 payment verifier.

    Generates 402 challenge responses and verifies payment tokens
    (transaction hashes) against on-chain data.  All public methods return
    pure data objects — the caller is responsible for mapping them into
    HTTP responses.

    Double-spend prevention is handled via an in-memory tx_hash set.
    This is sufficient for single-process async servers; for multi-process
    deployments, replace with a shared store (Redis, DB, etc.).
    """

    def __init__(self, chain_registry: ChainRegistry, rpc_manager: RPCManager) -> None:
        self._chains = chain_registry
        self._rpc = rpc_manager
        self._used_tx_hashes: set[str] = set()

    # -- public API ----------------------------------------------------------

    def generate_402_response(
        self,
        recipient: str,
        chain: ChainId,
        token: str,
        amount: TokenAmount,
        memo: str | None = None,
        expires_in_seconds: int = 300,
        *,
        network: Network = Network.MAINNET,
    ) -> X402ChallengeResponse:
        """Build a 402 Payment Required challenge response.

        Returns an :class:`X402ChallengeResponse` whose ``body`` is a
        JSON-serialisable dict that the client SDK can parse.
        """
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in_seconds)

        body: dict = {
            "recipient": recipient,
            "chain": chain.value,
            "token": token,
            "amount": {
                "amount": amount.amount,
                "decimals": amount.decimals,
                "symbol": amount.symbol,
            },
            "network": network.value,
            "memo": memo,
            "expires_at": expires_at.isoformat(),
        }

        return X402ChallengeResponse(
            status_code=402,
            headers={"Content-Type": "application/json"},
            body=body,
        )

    async def verify_payment(
        self,
        payment_token: str,
        expected_recipient: str,
        expected_chain: ChainId,
        min_amount: TokenAmount,
    ) -> VerificationResult:
        """Verify that *payment_token* represents a valid on-chain payment.

        Verification steps:
        1. Validate tx_hash format (non-empty).
        2. Double-spend check against the in-memory dedup set.
        3. Verify that the requested chain is supported.
        4. On-chain transaction lookup (skeleton — returns mock receipt).
        5. Record the tx_hash to prevent replay.

        Returns :class:`VerificationResult` for all expected failure modes.
        Raises :class:`X402VerificationError` only on truly unexpected
        internal errors.
        """
        # Step 1: Decode payment_token → tx_hash
        tx_hash = payment_token.strip()

        if not tx_hash:
            logger.warning("Empty or whitespace-only payment token received")
            return VerificationResult(valid=False, error="invalid payment token: empty tx_hash")

        # Step 2: Double-spend prevention — register before await to avoid
        # TOCTOU race in concurrent asyncio coroutines.
        if tx_hash in self._used_tx_hashes:
            logger.warning("Double-spend attempt detected: %s", tx_hash)
            return VerificationResult(
                valid=False,
                error=f"double spend: tx_hash {tx_hash} has already been used",
            )
        self._used_tx_hashes.add(tx_hash)  # Reserve early

        # Step 3: Verify the chain is supported
        try:
            self._chains.get(expected_chain)
        except ChainNotSupportedError:
            self._used_tx_hashes.discard(tx_hash)  # Rollback reservation
            logger.warning("Chain not supported for verification: %s", expected_chain.value)
            return VerificationResult(
                valid=False,
                error=f"chain not supported: {expected_chain.value}",
            )

        # Step 4: On-chain transaction lookup (skeleton implementation)
        try:
            receipt = await self._lookup_transaction(
                tx_hash=tx_hash,
                expected_recipient=expected_recipient,
                expected_chain=expected_chain,
                min_amount=min_amount,
            )
        except Exception as exc:
            self._used_tx_hashes.discard(tx_hash)  # Rollback reservation
            raise X402VerificationError(
                tx_hash=tx_hash,
                reason=f"unexpected error during on-chain lookup: {exc}",
            ) from exc

        logger.info("Payment verified: tx_hash=%s chain=%s", tx_hash, expected_chain.value)

        return VerificationResult(valid=True, receipt=receipt)

    # -- internals -----------------------------------------------------------

    async def _lookup_transaction(
        self,
        tx_hash: str,
        expected_recipient: str,
        expected_chain: ChainId,
        min_amount: TokenAmount,
    ) -> X402PaymentReceipt:
        """Look up a transaction on-chain and return its receipt.

        .. note::
            This is a **skeleton implementation** that returns a mock receipt.
            A production implementation would query the chain client / RPC
            node, verify the recipient address, confirm the amount meets
            ``min_amount``, and check transaction finality.
        """
        logger.debug(
            "Skeleton on-chain lookup: tx_hash=%s chain=%s (returning mock receipt)",
            tx_hash,
            expected_chain.value,
        )

        # TODO: Replace with real on-chain verification:
        #   1. Query chain client for transaction details
        #   2. Verify tx.recipient == expected_recipient
        #   3. Verify tx.amount >= min_amount
        #   4. Verify transaction finality / confirmation count
        return X402PaymentReceipt(
            tx_hash=tx_hash,
            chain=expected_chain,
            payer="unknown",  # Would be extracted from on-chain data
            recipient=expected_recipient,
            amount=min_amount,
            timestamp=datetime.now(timezone.utc),
            raw_data=None,
        )
