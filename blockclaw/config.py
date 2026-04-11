"""
BlockClaw configuration via Pydantic Settings.
Loads from environment variables and .env file — no module-level side effects.
"""
from __future__ import annotations

from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict

from blockclaw.types import ChainId, Network


class RPCConfig(BaseModel):
    """RPC endpoint URLs per chain and network."""

    solana_devnet: str = "https://api.devnet.solana.com"
    solana_mainnet: str = "https://api.mainnet-beta.solana.com"
    base_testnet: str = "https://sepolia.base.org"
    base_mainnet: str = "https://mainnet.base.org"
    ethereum_testnet: str = "https://ethereum-sepolia-rpc.publicnode.com"
    ethereum_mainnet: str = "https://eth.llamarpc.com"
    sui_devnet: str = "https://fullnode.devnet.sui.io"
    sui_mainnet: str = "https://fullnode.mainnet.sui.io"
    tron_testnet: str = "https://nile.trongrid.io"
    tron_mainnet: str = "https://api.trongrid.io"

    def get_url(self, chain: ChainId, network: Network) -> str:
        """Return the RPC URL for a given chain and network."""
        key = f"{chain.value}_{network.value}"
        return getattr(self, key, self._fallback(chain))

    def _fallback(self, chain: ChainId) -> str:
        """Return the first available URL for a chain."""
        prefix = chain.value + "_"
        for attr in type(self).model_fields:
            if attr.startswith(prefix):
                return getattr(self, attr)
        raise ValueError(f"No RPC URL configured for chain: {chain}")


class BlockClawConfig(BaseSettings):
    """Top-level configuration for BlockClaw."""

    model_config = SettingsConfigDict(
        env_prefix="BLOCKCLAW_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    env: str = "development"
    default_chain: ChainId = ChainId.SOLANA
    enabled_chains: list[ChainId] = [ChainId.SOLANA]
    network: Network = Network.DEVNET

    # RPC
    rpc: RPCConfig = RPCConfig()

    # LLM (for agent mode)
    llm_provider: str = "grok"
    llm_model: str = "grok-4"
    llm_api_key: str | None = None
    llm_base_url: str | None = None  # Auto-resolved from provider if None

    # Wallet keys (optional — for software wallet auto-init)
    solana_private_key: str | None = None
    evm_private_key: str | None = None
    tron_private_key: str | None = None
    sui_private_key: str | None = None

    def get_llm_base_url(self) -> str:
        """Return the LLM API base URL, auto-resolved from provider if not set."""
        if self.llm_base_url:
            return self.llm_base_url
        provider_urls = {
            "grok": "https://api.x.ai/v1",
            "openai": "https://api.openai.com/v1",
            "groq": "https://api.groq.com/openai/v1",
        }
        return provider_urls.get(self.llm_provider, "https://api.openai.com/v1")

    @property
    def llm_client_type(self) -> str:
        """Return which client type to use: 'openai', 'anthropic', or 'google'."""
        if self.llm_provider in ("claude", "anthropic"):
            return "anthropic"
        if self.llm_provider in ("gemini", "google"):
            return "google"
        return "openai"  # grok, openai, groq, and any custom base_url
