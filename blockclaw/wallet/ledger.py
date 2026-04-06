"""
Ledger hardware wallet implementation.
Communicates with Ledger devices via HID for transaction signing.
"""
from __future__ import annotations

import logging
from typing import Any

from blockclaw.errors import LedgerConnectionError
from blockclaw.types import ChainId

logger = logging.getLogger(__name__)


class LedgerWallet:
    """Ledger hardware wallet — private keys never leave the device."""

    def __init__(
        self,
        chain: ChainId,
        derivation_path: str = "44'/501'/0'/0'",
        auto_connect: bool = True,
    ):
        self._chain = chain
        self._derivation_path = derivation_path
        self._address: str | None = None
        self._device = None

        if auto_connect:
            self._connect()

    def _connect(self) -> None:
        """Attempt to connect to a Ledger device via HID."""
        try:
            import hid

            devices = hid.enumerate(0x2C97)  # Ledger vendor ID
            if devices:
                self._device = hid.device()
                self._device.open_path(devices[0]["path"])
                logger.info("Ledger device connected (%d found)", len(devices))
            else:
                logger.warning("No Ledger device found")
        except Exception as e:
            logger.warning("Ledger connection failed: %s", e)

    @property
    def chain(self) -> ChainId:
        return self._chain

    @property
    def is_hardware(self) -> bool:
        return True

    @property
    def is_connected(self) -> bool:
        return self._device is not None

    @property
    def derivation_path(self) -> str:
        return self._derivation_path

    def get_address(self) -> str:
        """Get address from the Ledger device (APDU implementation pending)."""
        if not self._address:
            # TODO: Implement actual APDU command to derive address from Ledger
            self._address = "Ledger_0x1234567890abcdef"
        return self._address

    def sign_transaction(self, transaction: Any) -> bytes:
        """Request the Ledger device to sign a transaction."""
        if not self._device:
            raise LedgerConnectionError("Ledger is not connected")

        logger.info("Requesting Ledger signature for %s transaction", self._chain.value)
        # TODO: Implement actual APDU signing commands
        return b"ledger_signature_mock_1234567890"
