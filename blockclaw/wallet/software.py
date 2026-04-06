"""
Software wallet implementation using private keys.
Supports Solana (solders) and EVM (eth-account) chains.
"""
from __future__ import annotations

import logging
from typing import Any

from blockclaw.types import ChainId

logger = logging.getLogger(__name__)


class SoftwareWallet:
    """Private-key-based software wallet."""

    def __init__(self, chain: ChainId, private_key: str | None = None):
        self._chain = chain
        self._private_key = private_key
        self._address: str | None = None
        self._load_or_create()

    def _load_or_create(self) -> None:
        if self._private_key:
            self._load_from_key()
        else:
            self._create_test_wallet()

    def _load_from_key(self) -> None:
        if self._chain == ChainId.SOLANA:
            from solders.keypair import Keypair

            kp = Keypair.from_base58_string(self._private_key)
            self._address = str(kp.pubkey())
        else:
            from eth_account import Account

            acct = Account.from_key(self._private_key)
            self._address = acct.address
        logger.debug("Loaded wallet from private key: %s", self._address)

    def _create_test_wallet(self) -> None:
        if self._chain == ChainId.SOLANA:
            from solders.keypair import Keypair

            kp = Keypair()
            self._private_key = kp.secret().hex()
            self._address = str(kp.pubkey())
        elif self._chain in (ChainId.ETHEREUM, ChainId.BASE):
            try:
                from eth_account import Account

                acct = Account.create()
                self._private_key = acct.key.hex()
                self._address = acct.address
            except ImportError:
                import secrets

                self._private_key = secrets.token_hex(32)
                self._address = "0x" + secrets.token_hex(20)
                logger.warning(
                    "eth_account not installed — generated placeholder EVM wallet. "
                    "Install blockclaw[evm] for real key derivation."
                )
        else:
            import secrets

            self._private_key = secrets.token_hex(32)
            self._address = secrets.token_hex(32)
            logger.warning(
                "No chain-specific key library for %s — generated placeholder wallet.",
                self._chain.value,
            )
        logger.debug("Created test wallet: %s", self._address)

    @property
    def chain(self) -> ChainId:
        return self._chain

    @property
    def is_hardware(self) -> bool:
        return False

    def get_address(self) -> str:
        return self._address

    def sign_transaction(self, transaction: Any) -> bytes:
        raise NotImplementedError("Chain-specific signing not yet implemented")

    def export_private_key(self) -> str:
        """Export the private key. Use with caution."""
        return self._private_key
