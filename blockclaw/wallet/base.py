"""
Wallet base protocol.
Wallets hold keys and sign transactions — they do NOT query balances (that's a ChainClient concern).
"""
from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from blockclaw.types import ChainId


@runtime_checkable
class BaseWallet(Protocol):
    """Protocol that all wallet implementations must satisfy."""

    @property
    def chain(self) -> ChainId:
        """The blockchain this wallet operates on."""
        ...

    @property
    def is_hardware(self) -> bool:
        """Whether this wallet uses a hardware signing device."""
        ...

    def get_address(self) -> str:
        """Return the public address of this wallet."""
        ...

    def sign_transaction(self, transaction: Any) -> bytes:
        """Sign a raw transaction and return the signed bytes."""
        ...
