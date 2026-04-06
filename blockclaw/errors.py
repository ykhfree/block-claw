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
