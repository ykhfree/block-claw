"""Tests for WalletManager."""
from __future__ import annotations

import pytest

from blockclaw.errors import WalletNotFoundError
from blockclaw.types import ChainId
from blockclaw.wallet.base import BaseWallet
from blockclaw.wallet.manager import WalletManager


class FakeWallet:
    """Minimal wallet for testing — satisfies BaseWallet Protocol."""

    def __init__(self, chain: ChainId, address: str, hardware: bool = False):
        self._chain = chain
        self._address = address
        self._hardware = hardware

    @property
    def chain(self) -> ChainId:
        return self._chain

    @property
    def is_hardware(self) -> bool:
        return self._hardware

    def get_address(self) -> str:
        return self._address

    def sign_transaction(self, transaction) -> bytes:
        return b"fake_sig"


class TestBaseWalletProtocol:
    def test_fake_wallet_satisfies_protocol(self):
        w = FakeWallet(ChainId.SOLANA, "addr1")
        assert isinstance(w, BaseWallet)

    def test_non_wallet_does_not_satisfy_protocol(self):
        assert not isinstance("not a wallet", BaseWallet)


class TestWalletManager:
    def test_add_and_get_wallet(self):
        mgr = WalletManager()
        w = FakeWallet(ChainId.SOLANA, "sol_addr")
        mgr.add_wallet(w)
        assert mgr.get_wallet(ChainId.SOLANA) is w
        assert mgr.get_address(ChainId.SOLANA) == "sol_addr"

    def test_get_wallet_raises_when_empty(self):
        mgr = WalletManager()
        with pytest.raises(WalletNotFoundError):
            mgr.get_wallet(ChainId.SOLANA)

    def test_multiple_wallets_per_chain(self):
        mgr = WalletManager()
        w1 = FakeWallet(ChainId.SOLANA, "addr1")
        w2 = FakeWallet(ChainId.SOLANA, "addr2")
        mgr.add_wallet(w1)
        mgr.add_wallet(w2)

        # First wallet is active by default
        assert mgr.get_wallet(ChainId.SOLANA) is w1

        # Switch active
        mgr.set_active(ChainId.SOLANA, 1)
        assert mgr.get_wallet(ChainId.SOLANA) is w2

    def test_set_active_invalid_index_raises(self):
        mgr = WalletManager()
        w = FakeWallet(ChainId.SOLANA, "addr1")
        mgr.add_wallet(w)
        with pytest.raises(WalletNotFoundError):
            mgr.set_active(ChainId.SOLANA, 5)

    def test_list_wallets_all(self):
        mgr = WalletManager()
        w1 = FakeWallet(ChainId.SOLANA, "sol")
        w2 = FakeWallet(ChainId.ETHEREUM, "eth")
        mgr.add_wallet(w1)
        mgr.add_wallet(w2)
        assert len(mgr.list_wallets()) == 2

    def test_list_wallets_by_chain(self):
        mgr = WalletManager()
        w1 = FakeWallet(ChainId.SOLANA, "sol1")
        w2 = FakeWallet(ChainId.SOLANA, "sol2")
        w3 = FakeWallet(ChainId.ETHEREUM, "eth1")
        mgr.add_wallet(w1)
        mgr.add_wallet(w2)
        mgr.add_wallet(w3)
        assert len(mgr.list_wallets(ChainId.SOLANA)) == 2
        assert len(mgr.list_wallets(ChainId.ETHEREUM)) == 1
        assert len(mgr.list_wallets(ChainId.SUI)) == 0

    def test_supported_chains(self):
        mgr = WalletManager()
        mgr.add_wallet(FakeWallet(ChainId.SOLANA, "sol"))
        mgr.add_wallet(FakeWallet(ChainId.BASE, "base"))
        assert set(mgr.supported_chains) == {ChainId.SOLANA, ChainId.BASE}

    def test_sign_transaction_delegates(self):
        mgr = WalletManager()
        mgr.add_wallet(FakeWallet(ChainId.SOLANA, "sol"))
        sig = mgr.sign_transaction(ChainId.SOLANA, b"tx_data")
        assert sig == b"fake_sig"

    def test_get_wallet_info(self):
        mgr = WalletManager()
        mgr.add_wallet(FakeWallet(ChainId.SOLANA, "sol_addr", hardware=True))
        info = mgr.get_wallet_info(ChainId.SOLANA)
        assert info["type"] == "hardware"
        assert info["address"] == "sol_addr"
        assert info["is_hardware"] is True

    def test_multi_chain_isolation(self):
        """Wallets for different chains don't interfere with each other."""
        mgr = WalletManager()
        sol = FakeWallet(ChainId.SOLANA, "sol")
        eth = FakeWallet(ChainId.ETHEREUM, "eth")
        mgr.add_wallet(sol)
        mgr.add_wallet(eth)
        assert mgr.get_wallet(ChainId.SOLANA) is sol
        assert mgr.get_wallet(ChainId.ETHEREUM) is eth
