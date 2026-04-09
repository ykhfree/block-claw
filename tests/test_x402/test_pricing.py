"""Tests for x402 PriceFeed protocol and StablecoinPriceFeed."""
from __future__ import annotations

import pytest

from blockclaw.types import ChainId
from blockclaw.x402.pricing import PriceFeed, StablecoinPriceFeed


class TestStablecoinPriceFeed:
    """Unit tests for StablecoinPriceFeed.get_usd_price()."""

    @pytest.mark.asyncio
    async def test_usdc_returns_one(self):
        feed = StablecoinPriceFeed()
        price = await feed.get_usd_price("USDC", ChainId.ETHEREUM)
        assert price == 1.0

    @pytest.mark.asyncio
    async def test_usdt_returns_one(self):
        feed = StablecoinPriceFeed()
        price = await feed.get_usd_price("USDT", ChainId.ETHEREUM)
        assert price == 1.0

    @pytest.mark.asyncio
    async def test_dai_returns_one(self):
        feed = StablecoinPriceFeed()
        price = await feed.get_usd_price("DAI", ChainId.BASE)
        assert price == 1.0

    @pytest.mark.asyncio
    async def test_busd_returns_one(self):
        feed = StablecoinPriceFeed()
        price = await feed.get_usd_price("BUSD", ChainId.ETHEREUM)
        assert price == 1.0

    @pytest.mark.asyncio
    async def test_tusd_returns_one(self):
        feed = StablecoinPriceFeed()
        price = await feed.get_usd_price("TUSD", ChainId.ETHEREUM)
        assert price == 1.0

    @pytest.mark.asyncio
    async def test_frax_returns_one(self):
        feed = StablecoinPriceFeed()
        price = await feed.get_usd_price("FRAX", ChainId.ETHEREUM)
        assert price == 1.0

    @pytest.mark.asyncio
    async def test_case_insensitive_lowercase(self):
        """Lowercase 'usdc' should resolve to 1.0."""
        feed = StablecoinPriceFeed()
        price = await feed.get_usd_price("usdc", ChainId.ETHEREUM)
        assert price == 1.0

    @pytest.mark.asyncio
    async def test_case_insensitive_mixed(self):
        """Mixed-case 'UsDt' should resolve to 1.0."""
        feed = StablecoinPriceFeed()
        price = await feed.get_usd_price("UsDt", ChainId.ETHEREUM)
        assert price == 1.0

    @pytest.mark.asyncio
    async def test_sol_returns_none(self):
        """SOL is not a stablecoin — should return None."""
        feed = StablecoinPriceFeed()
        price = await feed.get_usd_price("SOL", ChainId.SOLANA)
        assert price is None

    @pytest.mark.asyncio
    async def test_eth_returns_none(self):
        """ETH is not a stablecoin — should return None."""
        feed = StablecoinPriceFeed()
        price = await feed.get_usd_price("ETH", ChainId.ETHEREUM)
        assert price is None

    @pytest.mark.asyncio
    async def test_unknown_token_returns_none(self):
        """Arbitrary unknown token should return None."""
        feed = StablecoinPriceFeed()
        price = await feed.get_usd_price("FOOBAR", ChainId.ETHEREUM)
        assert price is None

    @pytest.mark.asyncio
    async def test_chain_does_not_affect_stablecoin_result(self):
        """USDC returns 1.0 regardless of which chain is queried."""
        feed = StablecoinPriceFeed()
        for chain in ChainId:
            price = await feed.get_usd_price("USDC", chain)
            assert price == 1.0

    def test_satisfies_price_feed_protocol(self):
        """StablecoinPriceFeed must satisfy the PriceFeed runtime-checkable Protocol."""
        feed = StablecoinPriceFeed()
        assert isinstance(feed, PriceFeed)
