"""
x402 token-to-USD price resolution.

Defines the PriceFeed protocol and a built-in StablecoinPriceFeed that
returns 1.0 USD for well-known stablecoin symbols.
"""
from __future__ import annotations

from typing import Protocol, runtime_checkable

from blockclaw.types import ChainId

# Canonical stablecoin symbols whose USD price is fixed at 1.0.
_STABLECOINS = {"USDC", "USDT", "DAI", "BUSD", "TUSD", "FRAX"}


@runtime_checkable
class PriceFeed(Protocol):
    """Protocol for resolving a token's USD price on a given chain."""

    async def get_usd_price(self, token: str, chain: ChainId) -> float | None:
        """Return USD price per token unit, or None if unknown."""
        ...


class StablecoinPriceFeed:
    """Price feed that returns 1.0 USD for known stablecoin symbols.

    Unknown tokens (e.g. SOL, ETH) return None so callers can fall back
    to the token quantity as a proxy amount.
    """

    async def get_usd_price(self, token: str, chain: ChainId) -> float | None:
        """Return 1.0 if *token* is a known stablecoin, else None."""
        if token.upper() in _STABLECOINS:
            return 1.0
        return None
