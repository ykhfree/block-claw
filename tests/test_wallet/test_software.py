"""Tests for SoftwareWallet."""
from __future__ import annotations

import pytest

from blockclaw.types import ChainId
from blockclaw.wallet.base import BaseWallet
from blockclaw.wallet.software import SoftwareWallet


class TestSoftwareWallet:
    def test_satisfies_protocol(self):
        w = SoftwareWallet(chain=ChainId.SOLANA)
        assert isinstance(w, BaseWallet)

    def test_creates_test_wallet_with_address(self):
        w = SoftwareWallet(chain=ChainId.SOLANA)
        addr = w.get_address()
        assert addr is not None
        assert len(addr) > 0

    def test_chain_property(self):
        w = SoftwareWallet(chain=ChainId.SOLANA)
        assert w.chain == ChainId.SOLANA

    def test_is_not_hardware(self):
        w = SoftwareWallet(chain=ChainId.SOLANA)
        assert w.is_hardware is False

    def test_export_private_key(self):
        w = SoftwareWallet(chain=ChainId.SOLANA)
        pk = w.export_private_key()
        assert pk is not None
        assert len(pk) > 0

    def test_unique_addresses_per_instance(self):
        w1 = SoftwareWallet(chain=ChainId.SOLANA)
        w2 = SoftwareWallet(chain=ChainId.SOLANA)
        assert w1.get_address() != w2.get_address()

    def test_sign_transaction_not_implemented(self):
        w = SoftwareWallet(chain=ChainId.SOLANA)
        with pytest.raises(NotImplementedError):
            w.sign_transaction(b"some_tx")
