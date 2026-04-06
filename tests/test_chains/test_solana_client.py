"""Tests for SolanaChainClient with mocked RPC."""
from __future__ import annotations

from unittest.mock import patch

import pytest

from blockclaw.chains.solana.client import SolanaChainClient
from blockclaw.types import ChainId, TokenAmount


def _mock_rpc_response(value):
    """Create a mock RPC JSON response."""
    return {"jsonrpc": "2.0", "id": 1, "result": value}


class TestSolanaChainClient:
    @pytest.fixture
    def client(self):
        return SolanaChainClient()

    def test_chain_id(self, client):
        assert client.chain_id == ChainId.SOLANA

    @pytest.mark.asyncio
    async def test_get_balance(self, client):
        with patch.object(client, "_rpc_request") as mock_rpc:
            mock_rpc.return_value = {"result": {"value": 2_500_000_000}}
            result = await client.get_balance("FakeAddress123")
            assert isinstance(result, TokenAmount)
            assert result.symbol == "SOL"
            assert result.decimals == 9
            assert result.amount == 2_500_000_000
            assert result.human_readable == 2.5
            mock_rpc.assert_called_once_with("getBalance", ["FakeAddress123"])

    @pytest.mark.asyncio
    async def test_get_balance_zero(self, client):
        with patch.object(client, "_rpc_request") as mock_rpc:
            mock_rpc.return_value = {"result": {"value": 0}}
            result = await client.get_balance("EmptyWallet")
            assert result.amount == 0
            assert result.human_readable == 0.0

    @pytest.mark.asyncio
    async def test_get_token_balance_stub(self, client):
        result = await client.get_token_balance("FakeAddress123", "TokenMint456")
        assert isinstance(result, TokenAmount)
        assert result.amount == 0

    @pytest.mark.asyncio
    async def test_request_airdrop(self, client):
        with patch.object(client, "_rpc_request") as mock_rpc, \
             patch.object(client, "_confirm_transaction", return_value=True):
            mock_rpc.return_value = {"result": "fake_sig_123"}
            sig = await client.request_airdrop("FakeAddress", 1.0)
            assert sig == "fake_sig_123"
            mock_rpc.assert_called_once_with(
                "requestAirdrop", ["FakeAddress", 1_000_000_000]
            )

    @pytest.mark.asyncio
    async def test_send_transaction(self, client):
        """Test send_transaction with mocked RPC calls."""
        from tests.test_wallet.test_manager import FakeWallet

        # send_transaction uses real solders, so we need a real SoftwareWallet
        from blockclaw.wallet.software import SoftwareWallet

        wallet = SoftwareWallet(chain=ChainId.SOLANA)

        with patch.object(client, "_rpc_request") as mock_rpc, \
             patch.object(client, "_confirm_transaction", return_value=True):
            mock_rpc.side_effect = [
                # getLatestBlockhash
                {
                    "result": {
                        "value": {
                            "blockhash": "EkSnNWid2cvwEVnVx9aBqawnmiCNiDgp3gUdkDPTKN1N",
                            "lastValidBlockHeight": 100,
                        }
                    }
                },
                # sendTransaction
                {"result": "tx_hash_abc123"},
            ]

            amount = TokenAmount(amount=100_000_000, decimals=9, symbol="SOL")
            # Create a second wallet as receiver
            receiver = SoftwareWallet(chain=ChainId.SOLANA)
            result = await client.send_transaction(wallet, receiver.get_address(), amount)
            assert result.success is True
            assert result.chain == ChainId.SOLANA
            assert result.tx_hash == "tx_hash_abc123"

    @pytest.mark.asyncio
    async def test_swap_not_implemented(self, client):
        from tests.test_wallet.test_manager import FakeWallet

        wallet = FakeWallet(ChainId.SOLANA, "sender_addr")
        amount = TokenAmount(amount=1_000_000_000, decimals=9, symbol="SOL")
        result = await client.swap(wallet, "SOL", "USDC", amount)
        assert result.success is False
        assert "not yet implemented" in result.error
