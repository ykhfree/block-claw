"""
BlockClaw core types.
Shared across all layers — no external dependencies beyond stdlib + pydantic.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class ChainId(str, Enum):
    SOLANA = "solana"
    ETHEREUM = "ethereum"
    BASE = "base"
    SUI = "sui"
    TRON = "tron"


class Network(str, Enum):
    MAINNET = "mainnet"
    TESTNET = "testnet"
    DEVNET = "devnet"


@dataclass(frozen=True)
class TokenAmount:
    """Represents a token amount with raw integer value and decimal precision."""

    amount: int  # Raw amount in smallest unit (lamports, wei, etc.)
    decimals: int
    symbol: str

    @property
    def human_readable(self) -> float:
        return self.amount / (10**self.decimals)

    def __str__(self) -> str:
        return f"{self.human_readable} {self.symbol}"


@dataclass(frozen=True)
class TransactionResult:
    """Result of a blockchain transaction."""

    success: bool
    tx_hash: str | None
    chain: ChainId
    error: str | None = None
    raw_data: dict | None = field(default=None, repr=False)


@dataclass(frozen=True)
class TransactionInfo:
    """On-chain transaction details retrieved from RPC lookup."""

    tx_hash: str
    chain: ChainId
    sender: str
    recipient: str
    amount: TokenAmount
    success: bool
    confirmations: int
    finalized: bool
    raw_data: dict | None = field(default=None, repr=False)
