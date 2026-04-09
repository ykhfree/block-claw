"""
x402 client — handles HTTP 402 Payment Required responses.

Sends HTTP requests via httpx, detects 402 challenges, evaluates payment
policy, executes on-chain payments, and retries with proof-of-payment.
"""
from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone

import httpx

from blockclaw.chains.registry import ChainRegistry
from blockclaw.errors import X402PaymentDeniedError, X402PaymentFailedError
from blockclaw.types import ChainId, Network, TokenAmount
from blockclaw.wallet.manager import WalletManager
from blockclaw.x402.policy import PaymentPolicy, PolicyEvaluator
from blockclaw.x402.pricing import PriceFeed
from blockclaw.x402.types import PaymentDecision, X402PaymentDetails, X402PaymentReceipt

logger = logging.getLogger(__name__)

# Header name used to attach the payment proof on retry
_PAYMENT_TOKEN_HEADER = "X-PAYMENT-TOKEN"


class X402Client:
    """Client-side x402 protocol handler.

    Wraps HTTP requests with automatic 402 handling: parse payment details,
    evaluate spending policy, execute on-chain payment, and retry.
    """

    def __init__(
        self,
        chain_registry: ChainRegistry,
        wallet_manager: WalletManager,
        policy: PaymentPolicy | None = None,
        approval_callback: Callable[[X402PaymentDetails], Awaitable[bool]] | None = None,
        *,
        price_feed: PriceFeed | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._chains = chain_registry
        self._wallets = wallet_manager
        self._evaluator = PolicyEvaluator(policy or PaymentPolicy())
        self._approval_callback = approval_callback
        self._price_feed = price_feed
        self._http_client = http_client

    # -- public API ----------------------------------------------------------

    async def request(self, method: str, url: str, **kwargs) -> httpx.Response:
        """Send an HTTP request; automatically handle 402 Payment Required.

        Any extra *kwargs* are forwarded to :pymethod:`httpx.AsyncClient.request`.
        """
        response = await self._send(method, url, **kwargs)

        if response.status_code == 402:
            logger.info("Received 402 for %s %s — initiating payment flow", method, url)
            return await self._handle_402(response, method, url, **kwargs)

        return response

    # -- internals -----------------------------------------------------------

    async def _handle_402(
        self, response: httpx.Response, method: str, url: str, **kwargs
    ) -> httpx.Response:
        """Parse 402 challenge, evaluate policy, pay if allowed, retry."""
        details = self._parse_payment_details(response, url)

        # Reject expired challenges before any payment is attempted.
        if details.expires_at is not None and datetime.now(timezone.utc) > details.expires_at:
            raise X402PaymentDeniedError(url, reason="challenge expired")

        # Resolve the USD value via price feed when available.
        amount_usd: float | None = None
        if self._price_feed is not None:
            usd_price = await self._price_feed.get_usd_price(details.token, details.chain)
            if usd_price is not None:
                amount_usd = details.amount.human_readable * usd_price

        decision = self._evaluator.evaluate(details, amount_usd=amount_usd)
        logger.info("Policy decision for %s: %s", url, decision.value)

        if decision is PaymentDecision.DENY:
            raise X402PaymentDeniedError(url, reason="policy denied payment")

        if decision is PaymentDecision.REQUIRE_APPROVAL:
            if self._approval_callback is None:
                raise X402PaymentDeniedError(
                    url, reason="approval required but no callback provided"
                )
            approved = await self._approval_callback(details)
            if not approved:
                raise X402PaymentDeniedError(url, reason="user denied payment")

        # AUTO_PAY or approved REQUIRE_APPROVAL → execute payment
        receipt = await self._execute_payment(details)
        logger.info("Payment complete: tx_hash=%s", receipt.tx_hash)

        # Record spending for cumulative policy tracking.
        # Use the resolved USD amount when a price feed was available;
        # otherwise fall back to human_readable as a token-quantity proxy.
        spent_usd = amount_usd if amount_usd is not None else details.amount.human_readable
        self._evaluator.record_payment(spent_usd)

        # Retry the original request with the payment proof header
        headers = dict(kwargs.pop("headers", None) or {})
        headers[_PAYMENT_TOKEN_HEADER] = receipt.tx_hash
        kwargs["headers"] = headers

        return await self._send(method, url, **kwargs)

    async def _execute_payment(self, details: X402PaymentDetails) -> X402PaymentReceipt:
        """Get wallet + chain client, send on-chain payment, return receipt."""
        try:
            wallet = self._wallets.get_wallet(details.chain)
        except Exception as exc:
            raise X402PaymentFailedError(
                details.resource_url, reason=f"no wallet available: {exc}"
            ) from exc

        try:
            client = self._chains.get(details.chain)
        except Exception as exc:
            raise X402PaymentFailedError(
                details.resource_url, reason=f"chain not supported: {exc}"
            ) from exc

        try:
            result = await client.send_transaction(wallet, details.recipient, details.amount)
        except Exception as exc:
            raise X402PaymentFailedError(
                details.resource_url, reason=f"transaction error: {exc}"
            ) from exc

        if not result.success:
            raise X402PaymentFailedError(
                details.resource_url,
                reason=result.error or "transaction returned success=False",
            )

        return X402PaymentReceipt(
            tx_hash=result.tx_hash or "",
            chain=details.chain,
            payer=wallet.get_address(),
            recipient=details.recipient,
            amount=details.amount,
            timestamp=datetime.now(timezone.utc),
            raw_data=result.raw_data,
        )

    # -- parsing -------------------------------------------------------------

    @staticmethod
    def _parse_payment_details(response: httpx.Response, url: str) -> X402PaymentDetails:
        """Extract :class:`X402PaymentDetails` from a 402 response body."""
        try:
            body = response.json()
        except Exception as exc:
            raise X402PaymentFailedError(url, reason=f"invalid JSON in 402 body: {exc}") from exc

        try:
            chain = ChainId(body["chain"])
            network = Network(body.get("network", "mainnet"))

            amount_data = body["amount"]
            amount = TokenAmount(
                amount=int(amount_data["amount"]),
                decimals=int(amount_data["decimals"]),
                symbol=str(amount_data["symbol"]),
            )

            expires_at: datetime | None = None
            if "expires_at" in body and body["expires_at"] is not None:
                expires_at = datetime.fromisoformat(body["expires_at"])

            return X402PaymentDetails(
                recipient=str(body["recipient"]),
                chain=chain,
                token=str(body.get("token", amount.symbol)),
                amount=amount,
                network=network,
                resource_url=url,
                expires_at=expires_at,
                memo=body.get("memo"),
            )
        except (KeyError, ValueError, TypeError) as exc:
            raise X402PaymentFailedError(
                url, reason=f"malformed 402 payment details: {exc}"
            ) from exc

    # -- HTTP transport ------------------------------------------------------

    async def _send(self, method: str, url: str, **kwargs) -> httpx.Response:
        """Send a single HTTP request, using the injected or a temporary client."""
        if self._http_client is not None:
            return await self._http_client.request(method, url, **kwargs)

        async with httpx.AsyncClient() as client:
            return await client.request(method, url, **kwargs)
