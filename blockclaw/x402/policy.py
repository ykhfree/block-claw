"""
x402 payment policy evaluation.

Defines spending limits, chain/token/domain restrictions, and the
evaluation logic that maps an ``X402PaymentDetails`` to a ``PaymentDecision``.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from urllib.parse import urlparse

from blockclaw.types import ChainId
from blockclaw.x402.types import PaymentDecision, X402PaymentDetails

logger = logging.getLogger(__name__)


@dataclass
class PaymentPolicy:
    """Declarative spending policy for x402 micropayments."""

    max_auto_amount_usd: float = 1.0
    max_total_amount_usd: float = 100.0
    allowed_chains: set[ChainId] | None = None  # None = all allowed
    allowed_domains: set[str] | None = None  # None = all allowed
    blocked_domains: set[str] | None = None  # None = no blocked domains
    allowed_tokens: set[str] | None = None  # None = all allowed
    require_approval_above_usd: float = 1.0


class PolicyEvaluator:
    """Evaluates x402 payment requests against a :class:`PaymentPolicy`.

    Evaluation order (exact):
        1. Blocked domain   -> DENY
        2. Chain not allowed -> DENY
        3. Token not allowed -> DENY
        4. Cumulative limit exceeded -> DENY
        5. Amount <= max_auto_amount_usd AND whitelisted domain -> AUTO_PAY
        6. Otherwise -> REQUIRE_APPROVAL
    """

    def __init__(self, policy: PaymentPolicy) -> None:
        self._policy = policy
        self._total_spent_usd: float = 0.0

    # -- public API ----------------------------------------------------------

    def evaluate(
        self, details: X402PaymentDetails, amount_usd: float | None = None
    ) -> PaymentDecision:
        """Return a :class:`PaymentDecision` for the given payment request.

        Args:
            details: Parsed 402 payment challenge.
            amount_usd: Optional USD value override. When provided, this is used
                instead of ``details.amount.human_readable`` for all USD-based
                comparisons (auto-pay threshold, cumulative limit). Pass None to
                fall back to the token quantity as a USD proxy.
        """
        domain = self._extract_domain(details.resource_url)
        if amount_usd is not None:
            amount_usd_resolved = amount_usd
        else:
            amount_usd_resolved = details.amount.human_readable

        # 1. Blocked domain
        if self._policy.blocked_domains is not None and domain in self._policy.blocked_domains:
            logger.info("DENY: domain %s is blocked", domain)
            return PaymentDecision.DENY

        # 2. Chain not allowed
        allowed_chains = self._policy.allowed_chains
        if allowed_chains is not None and details.chain not in allowed_chains:
            logger.info("DENY: chain %s not in allowed chains", details.chain)
            return PaymentDecision.DENY

        # 3. Token not allowed
        allowed_tokens = self._policy.allowed_tokens
        if allowed_tokens is not None and details.token not in allowed_tokens:
            logger.info("DENY: token %s not in allowed tokens", details.token)
            return PaymentDecision.DENY

        # 4. Cumulative limit exceeded
        if self._total_spent_usd + amount_usd_resolved > self._policy.max_total_amount_usd:
            logger.info(
                "DENY: cumulative %.2f + %.2f exceeds limit %.2f",
                self._total_spent_usd,
                amount_usd_resolved,
                self._policy.max_total_amount_usd,
            )
            return PaymentDecision.DENY

        # 5. Auto-pay: amount within auto threshold, below approval threshold,
        #    and domain whitelisted (or all allowed)
        domain_ok = (
            self._policy.allowed_domains is None or domain in self._policy.allowed_domains
        )
        auto_ceiling = min(
            self._policy.max_auto_amount_usd,
            self._policy.require_approval_above_usd,
        )
        if amount_usd_resolved <= auto_ceiling and domain_ok:
            return PaymentDecision.AUTO_PAY

        # 6. Fallback
        return PaymentDecision.REQUIRE_APPROVAL

    def record_payment(self, amount_usd: float) -> None:
        """Record a completed payment toward the cumulative spending total."""
        self._total_spent_usd += amount_usd

    # -- internals -----------------------------------------------------------

    @staticmethod
    def _extract_domain(url: str) -> str:
        """Extract the hostname from a URL string."""
        parsed = urlparse(url)
        return parsed.hostname or ""
