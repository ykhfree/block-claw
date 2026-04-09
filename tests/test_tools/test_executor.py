"""Tests for ToolExecutor."""
from __future__ import annotations

from unittest.mock import patch

import pytest

from blockclaw.chains.registry import ChainRegistry
from blockclaw.chains.solana.client import SolanaChainClient
from blockclaw.errors import ToolNotFoundError
from blockclaw.tools.executor import ToolExecutor
from blockclaw.types import ChainId, TokenAmount, TransactionResult
from blockclaw.wallet.manager import WalletManager
from blockclaw.wallet.software import SoftwareWallet

# Default mock responses for Solana RPC
_BALANCE_RESP = {"result": {"value": 1_230_000_000}}
_BLOCKHASH_RESP = {
    "result": {
        "value": {
            "blockhash": "EkSnNWid2cvwEVnVx9aBqawnmiCNiDgp3gUdkDPTKN1N",
            "lastValidBlockHeight": 100,
        }
    }
}
_SEND_TX_RESP = {"result": "mock_tx_hash_123"}


@pytest.fixture
def executor():
    """Create a ToolExecutor with Solana chain and a test wallet, RPC mocked."""
    wm = WalletManager()
    wm.add_wallet(SoftwareWallet(chain=ChainId.SOLANA))

    reg = ChainRegistry()
    reg.register(ChainId.SOLANA, SolanaChainClient)

    return ToolExecutor(chain_registry=reg, wallet_manager=wm)


class TestToolExecutor:
    @pytest.mark.asyncio
    async def test_get_balance(self, executor):
        client = executor._chains.get(ChainId.SOLANA)
        with patch.object(client, "_rpc_request", return_value=_BALANCE_RESP):
            result = await executor.execute("blockclaw_get_balance", chain="solana")
            assert "SOL" in result
            assert "1.23" in result

    @pytest.mark.asyncio
    async def test_get_balance_with_explicit_address(self, executor):
        client = executor._chains.get(ChainId.SOLANA)
        with patch.object(client, "_rpc_request", return_value=_BALANCE_RESP):
            result = await executor.execute(
                "blockclaw_get_balance", chain="solana", address="ExplicitAddr123"
            )
            assert "SOL" in result

    @pytest.mark.asyncio
    async def test_send_transaction(self, executor):
        client = executor._chains.get(ChainId.SOLANA)
        receiver = SoftwareWallet(chain=ChainId.SOLANA)
        with patch.object(client, "_rpc_request") as mock_rpc, \
             patch.object(client, "_confirm_transaction", return_value=True):
            mock_rpc.side_effect = [_BLOCKHASH_RESP, _SEND_TX_RESP]
            result = await executor.execute(
                "blockclaw_send_transaction",
                chain="solana",
                to=receiver.get_address(),
                amount=1.5,
            )
            assert "Sent" in result

    @pytest.mark.asyncio
    async def test_swap_token(self, executor):
        result = await executor.execute(
            "blockclaw_swap_token",
            chain="solana",
            from_token="SOL",
            to_token="USDC",
            amount=10.0,
        )
        # Swap is not yet implemented, so it returns failure
        assert "failed" in result.lower() or "not yet implemented" in result.lower()

    @pytest.mark.asyncio
    async def test_create_wallet(self, executor):
        result = await executor.execute("blockclaw_create_wallet", chain="solana")
        assert "Created" in result
        assert "solana" in result

    @pytest.mark.asyncio
    async def test_get_wallet_info(self, executor):
        result = await executor.execute("blockclaw_get_wallet_info", chain="solana")
        assert "solana" in result
        assert "software" in result

    @pytest.mark.asyncio
    async def test_get_wallet_info_no_wallet(self):
        wm = WalletManager()
        reg = ChainRegistry()
        reg.register(ChainId.SOLANA, SolanaChainClient)
        ex = ToolExecutor(chain_registry=reg, wallet_manager=wm)
        result = await ex.execute("blockclaw_get_wallet_info", chain="solana")
        assert "No wallet" in result

    @pytest.mark.asyncio
    async def test_unknown_tool_raises(self, executor):
        with pytest.raises(ToolNotFoundError):
            await executor.execute("nonexistent_tool", chain="solana")

    def test_available_tools(self, executor):
        tools = executor.available_tools
        assert "blockclaw_get_balance" in tools
        assert "blockclaw_send_transaction" in tools
        assert "blockclaw_airdrop" in tools
        assert "blockclaw_x402_pay" in tools
        assert "blockclaw_x402_verify" in tools
        assert "blockclaw_x402_policy" in tools
        assert len(tools) == 9

    @pytest.mark.asyncio
    async def test_airdrop(self, executor):
        client = executor._chains.get(ChainId.SOLANA)
        with patch.object(client, "_rpc_request", return_value={"result": "airdrop_sig"}), \
             patch.object(client, "_confirm_transaction", return_value=True):
            result = await executor.execute("blockclaw_airdrop", chain="solana", amount=1.0)
            assert "Airdropped" in result
            assert "1.0 SOL" in result
