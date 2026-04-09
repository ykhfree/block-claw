"""
BlockClaw exception hierarchy.
"""
from __future__ import annotations

from blockclaw.types import ChainId


class BlockClawError(Exception):
    """Base exception for all BlockClaw errors."""


class ChainNotSupportedError(BlockClawError):
    """Raised when a requested chain is not registered."""

    def __init__(self, chain: ChainId | str):
        super().__init__(f"Chain not supported: {chain}")
        self.chain = chain


class WalletNotFoundError(BlockClawError):
    """Raised when no wallet is available for the requested chain."""

    def __init__(self, chain: ChainId | str):
        super().__init__(f"No wallet found for chain: {chain}")
        self.chain = chain


class ToolNotFoundError(BlockClawError):
    """Raised when a requested tool name does not exist."""

    def __init__(self, tool_name: str):
        super().__init__(f"Tool not found: {tool_name}")
        self.tool_name = tool_name


class RPCError(BlockClawError):
    """Raised when an RPC call fails."""


class SigningError(BlockClawError):
    """Raised when transaction signing fails."""


class LedgerConnectionError(BlockClawError):
    """Raised when Ledger device communication fails."""


# --- x402 errors ---


class X402PaymentDeniedError(BlockClawError):
    """Raised when the payment policy denies an x402 payment."""

    def __init__(self, url: str, reason: str = ""):
        msg = f"Payment denied for {url}"
        if reason:
            msg += f": {reason}"
        super().__init__(msg)
        self.url = url
        self.reason = reason


class X402PaymentFailedError(BlockClawError):
    """Raised when an on-chain payment for an x402 request fails."""

    def __init__(self, url: str, reason: str = ""):
        msg = f"Payment failed for {url}"
        if reason:
            msg += f": {reason}"
        super().__init__(msg)
        self.url = url
        self.reason = reason


class X402VerificationError(BlockClawError):
    """Raised when payment verification fails after an x402 transaction."""

    def __init__(self, tx_hash: str, reason: str = ""):
        msg = f"Payment verification failed for tx {tx_hash}"
        if reason:
            msg += f": {reason}"
        super().__init__(msg)
        self.tx_hash = tx_hash
        self.reason = reason
