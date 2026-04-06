"""
Chain registry with lazy factory-based initialization.
Chain-specific dependencies are only imported when a chain is actually used.
"""
from __future__ import annotations

import logging
from collections.abc import Callable

from blockclaw.chains.base_client import ChainClient
from blockclaw.errors import ChainNotSupportedError
from blockclaw.types import ChainId

logger = logging.getLogger(__name__)


class ChainRegistry:
    """Registry of chain clients. Clients are lazily instantiated via factories."""

    def __init__(self) -> None:
        self._clients: dict[ChainId, ChainClient] = {}
        self._factories: dict[ChainId, Callable[[], ChainClient]] = {}

    def register(self, chain_id: ChainId, factory: Callable[[], ChainClient]) -> None:
        """Register a factory for a chain. The factory is called lazily on first use."""
        self._factories[chain_id] = factory
        logger.debug("Registered chain factory: %s", chain_id.value)

    def get(self, chain_id: ChainId) -> ChainClient:
        """Return the client for a chain, instantiating it from the factory if needed."""
        if chain_id not in self._clients:
            if chain_id not in self._factories:
                raise ChainNotSupportedError(chain_id)
            self._clients[chain_id] = self._factories[chain_id]()
            logger.debug("Instantiated chain client: %s", chain_id.value)
        return self._clients[chain_id]

    @property
    def supported_chains(self) -> list[ChainId]:
        """All chains that have a registered factory."""
        return list(self._factories.keys())

    @property
    def active_chains(self) -> list[ChainId]:
        """Chains that have been instantiated."""
        return list(self._clients.keys())
