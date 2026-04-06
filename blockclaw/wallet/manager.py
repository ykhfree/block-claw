"""
Unified wallet manager.
Pure registry — does not create wallets internally. Supports multiple wallets per chain.
"""
from __future__ import annotations

import logging
from typing import Any

from blockclaw.errors import WalletNotFoundError
from blockclaw.types import ChainId
from blockclaw.wallet.base import BaseWallet

logger = logging.getLogger(__name__)


class WalletManager:
    """Registry and router for wallets across multiple chains."""

    def __init__(self) -> None:
        self._wallets: dict[ChainId, list[BaseWallet]] = {}
        self._active_index: dict[ChainId, int] = {}

    def add_wallet(self, wallet: BaseWallet) -> None:
        """Register a wallet. The first wallet added for a chain becomes active."""
        chain = wallet.chain
        if chain not in self._wallets:
            self._wallets[chain] = []
            self._active_index[chain] = 0
        self._wallets[chain].append(wallet)
        logger.debug(
            "Wallet added for %s (%s): %s",
            chain.value,
            "hardware" if wallet.is_hardware else "software",
            wallet.get_address(),
        )

    def get_wallet(self, chain: ChainId) -> BaseWallet:
        """Return the active wallet for a chain."""
        if chain not in self._wallets or not self._wallets[chain]:
            raise WalletNotFoundError(chain)
        return self._wallets[chain][self._active_index[chain]]

    def list_wallets(self, chain: ChainId | None = None) -> list[BaseWallet]:
        """List all wallets, optionally filtered by chain."""
        if chain is not None:
            return list(self._wallets.get(chain, []))
        return [w for wallets in self._wallets.values() for w in wallets]

    def set_active(self, chain: ChainId, index: int) -> None:
        """Set the active wallet for a chain by index."""
        if chain not in self._wallets or index >= len(self._wallets[chain]):
            raise WalletNotFoundError(chain)
        self._active_index[chain] = index

    def get_address(self, chain: ChainId) -> str:
        """Shortcut to get the active wallet address for a chain."""
        return self.get_wallet(chain).get_address()

    def sign_transaction(self, chain: ChainId, transaction: Any) -> bytes:
        """Sign a transaction using the active wallet for a chain."""
        return self.get_wallet(chain).sign_transaction(transaction)

    @property
    def supported_chains(self) -> list[ChainId]:
        """Chains that have at least one wallet registered."""
        return [c for c, wallets in self._wallets.items() if wallets]

    def get_wallet_info(self, chain: ChainId) -> dict:
        """Return info about the active wallet for a chain."""
        wallet = self.get_wallet(chain)
        return {
            "type": "hardware" if wallet.is_hardware else "software",
            "chain": chain.value,
            "address": wallet.get_address(),
            "is_hardware": wallet.is_hardware,
        }
