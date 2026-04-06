"""Tests for EVMChainClient with mocked web3."""
from __future__ import annotations

from unittest.mock import MagicMock, patch, PropertyMock

import pytest

from blockclaw.chains.evm.client import EVMChainClient
from blockclaw.types import ChainId, TokenAmount


class TestEVMChainClient:
    @pytest.fixture
    def client(self):
        with patch("blockclaw.chains.evm.client.EVMChainClient._create_web3") as mock:
            mock_w3 = MagicMock()
            mock_w3.is_connected.return_value = True
            mock.return_value = mock_w3
            c = EVMChainClient(chain_id=ChainId.ETHEREUM)
            return c

    def test_chain_id(self, client):
        assert client.chain_id == ChainId.ETHEREUM

    @pytest.mark.asyncio
    async def test_get_balance(self, client):
        client._w3.to_checksum_address.return_value = "0xChecksum"
        client._w3.eth.get_balance.return_value = 1_500_000_000_000_000_000  # 1.5 ETH

        result = await client.get_balance("0xSomeAddress")
        assert isinstance(result, TokenAmount)
        assert result.symbol == "ETH"
        assert result.decimals == 18
        assert result.human_readable == 1.5

    @pytest.mark.asyncio
    async def test_get_balance_zero(self, client):
        client._w3.to_checksum_address.return_value = "0xChecksum"
        client._w3.eth.get_balance.return_value = 0

        result = await client.get_balance("0xEmpty")
        assert result.amount == 0

    @pytest.mark.asyncio
    async def test_get_token_balance_stub(self, client):
        result = await client.get_token_balance("0xAddr", "0xToken")
        assert isinstance(result, TokenAmount)
        assert result.amount == 0

    @pytest.mark.asyncio
    async def test_send_transaction(self, client):
        client._w3.to_checksum_address.side_effect = lambda x: x
        client._w3.eth.get_transaction_count.return_value = 0
        client._w3.eth.gas_price = 20_000_000_000
        mock_signed = MagicMock()
        mock_signed.raw_transaction = b"\x00"
        client._w3.eth.account.sign_transaction.return_value = mock_signed
        client._w3.eth.send_raw_transaction.return_value = b"\xab" * 32
        client._w3.eth.wait_for_transaction_receipt.return_value = {"status": 1}

        from blockclaw.wallet.software import SoftwareWallet

        wallet = SoftwareWallet(chain=ChainId.ETHEREUM)
        amount = TokenAmount(amount=100_000_000_000_000_000, decimals=18, symbol="ETH")
        result = await client.send_transaction(wallet, "0xReceiver", amount)
        assert result.success is True
        assert result.chain == ChainId.ETHEREUM
        assert result.tx_hash is not None

    @pytest.mark.asyncio
    async def test_swap_not_implemented(self, client):
        from tests.test_wallet.test_manager import FakeWallet

        wallet = FakeWallet(ChainId.ETHEREUM, "0xSender")
        amount = TokenAmount(amount=10**18, decimals=18, symbol="ETH")
        result = await client.swap(wallet, "ETH", "USDC", amount)
        assert result.success is False
        assert "not yet implemented" in result.error

    def test_base_chain_supported(self):
        with patch("blockclaw.chains.evm.client.EVMChainClient._create_web3") as mock:
            mock.return_value = MagicMock()
            c = EVMChainClient(chain_id=ChainId.BASE)
            assert c.chain_id == ChainId.BASE


class TestEVMWalletCreation:
    def test_create_ethereum_wallet(self):
        from blockclaw.wallet.software import SoftwareWallet

        w = SoftwareWallet(chain=ChainId.ETHEREUM)
        addr = w.get_address()
        assert addr is not None
        assert addr.startswith("0x")

    def test_ethereum_sign_returns_private_key(self):
        from blockclaw.wallet.software import SoftwareWallet

        w = SoftwareWallet(chain=ChainId.ETHEREUM)
        result = w.sign_transaction({"dummy": "tx"})
        assert isinstance(result, str)
