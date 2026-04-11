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

            # Try hex first (BlockClaw's own export format), then base58
            try:
                secret_bytes = bytes.fromhex(self._private_key)
                kp = Keypair.from_seed(secret_bytes[:32])
            except (ValueError, Exception):
                kp = Keypair.from_base58_string(self._private_key)
            self._address = str(kp.pubkey())
        elif self._chain == ChainId.TRON:
            from tronpy.keys import PrivateKey

            pk = PrivateKey(bytes.fromhex(self._private_key))
            self._address = pk.public_key.to_base58check_address()
        elif self._chain == ChainId.SUI:
            raise NotImplementedError(
                "Loading Sui wallets from private key is not yet supported. "
                "Use SoftwareWallet(chain=ChainId.SUI) for auto-generated wallets."
            )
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
        elif self._chain == ChainId.TRON:
            try:
                from tronpy.keys import PrivateKey

                pk = PrivateKey.random()
                self._private_key = pk.hex()
                self._address = pk.public_key.to_base58check_address()
            except ImportError:
                import secrets

                self._private_key = secrets.token_hex(32)
                self._address = "T" + secrets.token_hex(16)
                logger.warning(
                    "tronpy not installed — generated placeholder Tron wallet. "
                    "Install blockclaw[tron] for real key derivation."
                )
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

    def sign_transaction(self, transaction: Any) -> Any:
        """Sign a transaction.
        - Solana: expects MessageV0, returns VersionedTransaction
        - EVM: returns hex private key (web3 signs externally)
        - Tron: returns hex private key (tronpy signs externally)
        """
        if self._chain == ChainId.SOLANA:
            return self._sign_solana(transaction)
        if self._chain in (ChainId.ETHEREUM, ChainId.BASE):
            return self._private_key
        if self._chain == ChainId.TRON:
            return self._private_key
        raise NotImplementedError(f"Signing not yet implemented for {self._chain.value}")

    def _sign_solana(self, message: Any) -> Any:
        """Sign a Solana MessageV0 and return a VersionedTransaction."""
        from solders.transaction import VersionedTransaction

        kp = self._get_solana_keypair()
        return VersionedTransaction(message, [kp])

    def _get_solana_keypair(self):
        """Recover solders Keypair from stored private key."""
        from solders.keypair import Keypair

        secret_bytes = bytes.fromhex(self._private_key)
        return Keypair.from_seed(secret_bytes[:32])

    def export_private_key(self) -> str:
        """Export the private key. Use with caution."""
        return self._private_key
