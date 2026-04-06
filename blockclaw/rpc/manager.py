"""
RPC manager for multi-chain endpoint management with health checks.
"""
from __future__ import annotations

import logging

import requests

from blockclaw.config import RPCConfig
from blockclaw.types import ChainId, Network

logger = logging.getLogger(__name__)


class RPCManager:
    """Manages RPC endpoints per chain/network with health checking."""

    def __init__(self, rpc_config: RPCConfig | None = None, network: Network = Network.DEVNET):
        self._config = rpc_config or RPCConfig()
        self._network = network
        self._timeout = 10

    def get_url(self, chain: ChainId, network: Network | None = None) -> str:
        """Return the RPC URL for a chain and network."""
        return self._config.get_url(chain, network or self._network)

    def check_health(self, rpc_url: str) -> bool:
        """Check if an RPC endpoint is responsive."""
        try:
            response = requests.post(
                rpc_url,
                json={"jsonrpc": "2.0", "id": 1, "method": "getHealth"},
                timeout=self._timeout,
            )
            return response.status_code == 200
        except Exception:
            logger.debug("RPC health check failed for %s", rpc_url)
            return False
