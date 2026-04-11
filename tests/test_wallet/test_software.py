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

    def test_sign_solana_transaction(self):
        """SoftwareWallet can sign a Solana MessageV0."""
        from solders.hash import Hash
        from solders.message import MessageV0
        from solders.pubkey import Pubkey
        from solders.system_program import TransferParams, transfer
        from solders.transaction import VersionedTransaction

        w = SoftwareWallet(chain=ChainId.SOLANA)
        sender = Pubkey.from_string(w.get_address())
        receiver = Pubkey.from_string(SoftwareWallet(chain=ChainId.SOLANA).get_address())
        ix = transfer(TransferParams(from_pubkey=sender, to_pubkey=receiver, lamports=1000))
        msg = MessageV0.try_compile(
            payer=sender,
            instructions=[ix],
            address_lookup_table_accounts=[],
            recent_blockhash=Hash.default(),
        )
        signed = w.sign_transaction(msg)
        assert isinstance(signed, VersionedTransaction)

    def test_sign_evm_returns_private_key(self):
        w = SoftwareWallet(chain=ChainId.ETHEREUM)
        result = w.sign_transaction({"dummy": "tx"})
        assert isinstance(result, str)
        assert len(result) > 0


class TestSolanaKeyRoundTrip:
    """Exported hex keys should be re-importable."""

    def test_hex_key_round_trip(self):
        """A wallet created randomly exports hex; loading that hex should give same address."""
        w1 = SoftwareWallet(chain=ChainId.SOLANA)
        exported_hex = w1.export_private_key()
        # exported_hex is kp.secret().hex() — load it back
        w2 = SoftwareWallet(chain=ChainId.SOLANA, private_key=exported_hex)
        assert w2.get_address() == w1.get_address()


class TestSuiKeyLoading:
    """Sui should not silently derive an Ethereum address."""

    def test_sui_private_key_raises_not_implemented(self):
        """Loading a Sui wallet from private key should raise, not use EVM loader."""
        with pytest.raises(NotImplementedError, match="[Ss]ui"):
            SoftwareWallet(chain=ChainId.SUI, private_key="deadbeef" * 8)
