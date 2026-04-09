"""
x402 protocol types.
Frozen dataclasses for HTTP 402-based micropayments.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

from blockclaw.types import ChainId, Network, TokenAmount


class PaymentDecision(str, Enum):
    """Policy decision for whether to execute a payment."""

    AUTO_PAY = "auto_pay"
    REQUIRE_APPROVAL = "require_approval"
    DENY = "deny"


@dataclass(frozen=True)
class X402PaymentDetails:
    """Payment requirements extracted from a 402 challenge response."""

    recipient: str  # Payment recipient address
    chain: ChainId
    token: str  # "native" | "USDC" | "USDT" | mint address
    amount: TokenAmount
    network: Network
    resource_url: str  # Original requested URL
    expires_at: datetime | None = None
    memo: str | None = None


@dataclass(frozen=True)
class X402PaymentReceipt:
    """Proof-of-payment after a successful on-chain transaction."""

    tx_hash: str
    chain: ChainId
    payer: str
    recipient: str
    amount: TokenAmount
    timestamp: datetime
    raw_data: dict | None = field(default=None, repr=False)


@dataclass(frozen=True)
class VerificationResult:
    """Result of verifying a payment receipt on-chain."""

    valid: bool
    receipt: X402PaymentReceipt | None = None
    error: str | None = None


@dataclass(frozen=True)
class X402ChallengeResponse:
    """Parsed HTTP 402 challenge from a server."""

    status_code: int  # Always 402
    headers: dict[str, str] = field(default_factory=dict)
    body: dict = field(default_factory=dict)
