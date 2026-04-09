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

# ---------------------------------------------------------------------------
# x402 tool definitions
# ---------------------------------------------------------------------------

X402_PAY = ToolDefinition(
    name="blockclaw_x402_pay",
    description="Pay for x402-protected endpoint. Sends an HTTP request and automatically "
    "handles 402 Payment Required challenges by executing on-chain payment.",
    parameters=[
        ToolParameter("url", "string", "URL of the x402-protected endpoint"),
        ToolParameter(
            "method", "string",
            "HTTP method (GET, POST, PUT, etc.).",
            required=False, default="GET",
        ),
        ToolParameter(
            "force_approve", "boolean",
            "Skip approval prompt and auto-pay regardless of amount.",
            required=False, default=False,
        ),
    ],
    category="x402",
)

X402_VERIFY = ToolDefinition(
    name="blockclaw_x402_verify",
    description="Verify an x402 payment token (transaction hash) against on-chain data. "
    "Checks that the payment meets the expected recipient, chain, and minimum amount.",
    parameters=[
        ToolParameter("payment_token", "string", "Payment token (tx hash) to verify"),
        ToolParameter(
            "chain", "string", "Blockchain where the payment was made",
            enum=["solana", "ethereum", "base", "sui", "tron"],
        ),
        ToolParameter("recipient", "string", "Expected recipient address"),
        ToolParameter("min_amount", "number", "Minimum amount in human-readable units"),
        ToolParameter(
            "token", "string",
            "Token symbol (e.g. USDC, SOL, ETH).",
            required=False, default="USDC",
        ),
    ],
    category="x402",
)

X402_POLICY = ToolDefinition(
    name="blockclaw_x402_policy",
    description="View or update the x402 payment policy. Controls auto-pay limits, "
    "allowed/blocked domains, and other spending restrictions.",
    parameters=[
        ToolParameter(
            "action", "string", "View current policy or update it",
            enum=["view", "update"],
        ),
        ToolParameter(
            "max_auto_amount_usd", "number",
            "Maximum amount (USD) to auto-pay without approval.",
            required=False,
        ),
        ToolParameter(
            "allowed_domains", "string",
            "Comma-separated list of domains allowed for auto-pay.",
            required=False,
        ),
        ToolParameter(
            "blocked_domains", "string",
            "Comma-separated list of domains to always deny.",
            required=False,
        ),
    ],
    category="x402",
)

ALL_TOOLS: list[ToolDefinition] = [
    GET_BALANCE,
    SEND_TRANSACTION,
    SWAP_TOKEN,
    CREATE_WALLET,
    GET_WALLET_INFO,
    AIRDROP,
    X402_PAY,
    X402_VERIFY,
    X402_POLICY,
]
