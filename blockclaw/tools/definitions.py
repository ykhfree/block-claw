"""
Framework-agnostic tool definitions.
Pure dataclasses — no framework imports, no execution logic.
These definitions are consumed by adapters to generate framework-specific tools.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ToolParameter:
    """Describes a single parameter for a tool."""

    name: str
    type: str  # "string", "number", "integer", "boolean"
    description: str
    required: bool = True
    enum: list[str] | None = None
    default: Any = None


@dataclass(frozen=True)
class ToolDefinition:
    """Describes a tool that can be invoked by an AI agent."""

    name: str
    description: str
    parameters: list[ToolParameter] = field(default_factory=list)
    category: str = "blockchain"


# ---------------------------------------------------------------------------
# Canonical tool definitions
# ---------------------------------------------------------------------------

CHAIN_PARAM = ToolParameter(
    "chain", "string", "Blockchain to use",
    enum=["solana", "ethereum", "base", "sui", "tron"],
)

GET_BALANCE = ToolDefinition(
    name="blockclaw_get_balance",
    description="Get the native token or SPL/ERC-20 token balance for a wallet address.",
    parameters=[
        CHAIN_PARAM,
        ToolParameter(
            "address", "string",
            "Wallet address. If omitted, uses the active wallet.",
            required=False,
        ),
        ToolParameter(
            "token", "string",
            "Token symbol or mint address. Defaults to native token.",
            required=False, default="native",
        ),
    ],
)

SEND_TRANSACTION = ToolDefinition(
    name="blockclaw_send_transaction",
    description="Send tokens from the active wallet to a destination address.",
    parameters=[
        CHAIN_PARAM,
        ToolParameter("to", "string", "Destination wallet address"),
        ToolParameter("amount", "number", "Amount to send in human-readable units"),
        ToolParameter(
            "token", "string",
            "Token to send. Defaults to native token.",
            required=False, default="native",
        ),
    ],
)

SWAP_TOKEN = ToolDefinition(
    name="blockclaw_swap_token",
    description="Swap one token for another via a DEX aggregator (Jupiter, Uniswap, etc.).",
    parameters=[
        CHAIN_PARAM,
        ToolParameter("from_token", "string", "Token to swap from"),
        ToolParameter("to_token", "string", "Token to swap to"),
        ToolParameter("amount", "number", "Amount of from_token to swap in human-readable units"),
    ],
)

CREATE_WALLET = ToolDefinition(
    name="blockclaw_create_wallet",
    description="Create a new software wallet for a given blockchain.",
    parameters=[
        CHAIN_PARAM,
    ],
)

GET_WALLET_INFO = ToolDefinition(
    name="blockclaw_get_wallet_info",
    description="Get information about the active wallet for a given chain.",
    parameters=[
        CHAIN_PARAM,
    ],
)

AIRDROP = ToolDefinition(
    name="blockclaw_airdrop",
    description="Request free test tokens on a testnet/devnet. Only works on test networks.",
    parameters=[
        ToolParameter(
            "chain", "string", "Blockchain to airdrop on",
            enum=["solana"],
        ),
        ToolParameter(
            "amount", "number",
            "Amount of tokens to request (e.g. 1.0 SOL).",
            required=False, default=1.0,
        ),
    ],
)

ALL_TOOLS: list[ToolDefinition] = [
    GET_BALANCE,
    SEND_TRANSACTION,
    SWAP_TOKEN,
    CREATE_WALLET,
    GET_WALLET_INFO,
    AIRDROP,
]
