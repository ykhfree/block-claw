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

# Maps "native" alias to each chain's actual token symbol
_NATIVE_SYMBOLS: dict[ChainId, str] = {
    ChainId.SOLANA: "SOL",
    ChainId.ETHEREUM: "ETH",
    ChainId.BASE: "ETH",
    ChainId.TRON: "TRX",
    ChainId.SUI: "SUI",
}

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
        expected_token: str | None = None,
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

        # Step 4: On-chain transaction lookup
        try:
            receipt = await self._lookup_transaction(
                tx_hash=tx_hash,
                expected_recipient=expected_recipient,
                expected_chain=expected_chain,
                min_amount=min_amount,
                expected_token=expected_token,
            )
        except X402VerificationError as exc:
            self._used_tx_hashes.discard(tx_hash)  # Rollback reservation
            logger.warning("Verification failed for %s: %s", tx_hash, exc.reason)
            return VerificationResult(valid=False, error=exc.reason)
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
        expected_token: str | None = None,
    ) -> X402PaymentReceipt:
        """Look up a transaction on-chain and verify payment conditions.

        Queries the chain client for the transaction, then verifies:
        - The transaction succeeded on-chain.
        - The transaction is finalized.
        - The recipient matches ``expected_recipient`` (case-insensitive).
        - The transferred amount is at least ``min_amount``.

        Raises:
            X402VerificationError: If any verification condition is not met.
        """
        chain_client = self._chains.get(expected_chain)

        logger.debug(
            "On-chain lookup: tx_hash=%s chain=%s",
            tx_hash,
            expected_chain.value,
        )

        info = await chain_client.get_transaction(tx_hash)

        # Verify the transaction succeeded on-chain
        if not info.success:
            raise X402VerificationError(
                tx_hash=tx_hash,
                reason=f"transaction failed on-chain: {tx_hash}",
            )

        # Verify the transaction is finalized
        if not info.finalized:
            raise X402VerificationError(
                tx_hash=tx_hash,
                reason=f"transaction not yet finalized: {tx_hash}",
            )

        # Verify the recipient address matches (case-insensitive)
        if info.recipient.lower() != expected_recipient.lower():
            raise X402VerificationError(
                tx_hash=tx_hash,
                reason=(
                    f"recipient mismatch: expected {expected_recipient!r},"
                    f" got {info.recipient!r}"
                ),
            )

        # Verify the token type matches (when specified)
        if expected_token is not None:
            # Resolve "native" to the chain's actual symbol
            resolved_token = expected_token
            if expected_token.lower() == "native":
                resolved_token = _NATIVE_SYMBOLS.get(expected_chain, expected_token)
            if info.amount.symbol.upper() != resolved_token.upper():
                raise X402VerificationError(
                    tx_hash=tx_hash,
                    reason=(
                        f"token mismatch: expected {resolved_token!r},"
                        f" got {info.amount.symbol!r}"
                    ),
                )

        # Verify the transferred amount meets the minimum.
        # Use exact integer arithmetic with cross-decimal normalization
        # to avoid float rounding (e.g. 10^18 - 1 rounding to 1.0).
        max_dec = max(info.amount.decimals, min_amount.decimals)
        info_scaled = info.amount.amount * (10 ** (max_dec - info.amount.decimals))
        min_scaled = min_amount.amount * (10 ** (max_dec - min_amount.decimals))
        if info_scaled < min_scaled:
            raise X402VerificationError(
                tx_hash=tx_hash,
                reason=(
                    f"insufficient amount: expected >= {min_amount.amount}"
                    f" (decimals={min_amount.decimals}),"
                    f" got {info.amount.amount} (decimals={info.amount.decimals})"
                ),
            )

        return X402PaymentReceipt(
            tx_hash=tx_hash,
            chain=expected_chain,
            payer=info.sender,
            recipient=info.recipient,
            amount=info.amount,
            timestamp=datetime.now(timezone.utc),
            raw_data=info.raw_data,
        )
