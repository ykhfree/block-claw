"""Tests for ToolExecutor."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from blockclaw.chains.registry import ChainRegistry
from blockclaw.chains.solana.client import SolanaChainClient
from blockclaw.errors import ToolNotFoundError
from blockclaw.tools.executor import ToolExecutor
from blockclaw.types import ChainId, TransactionResult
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

    @pytest.mark.asyncio
    async def test_send_transaction_usdc_uses_6_decimals(self, executor):
        """USDC should use 6 decimals, not 18."""
        from unittest.mock import AsyncMock
        chain_id = ChainId.SOLANA
        client = executor._chains.get(chain_id)
        client.send_transaction = AsyncMock(
            return_value=TransactionResult(success=True, tx_hash="tx1", chain=chain_id)
        )
        await executor.execute(
            "blockclaw_send_transaction",
            chain="solana", to="ReceiverAddr", amount=1.0, token="USDC",
        )
        call_args = client.send_transaction.call_args
        token_amount = call_args[0][2]  # 3rd positional arg
        assert token_amount.decimals == 6
        assert token_amount.amount == 1_000_000  # 1.0 * 10^6

    @pytest.mark.asyncio
    async def test_swap_token_usdc_uses_6_decimals(self, executor):
        """Swap with USDC should use 6 decimals."""
        from unittest.mock import AsyncMock
        chain_id = ChainId.SOLANA
        client = executor._chains.get(chain_id)
        client.swap = AsyncMock(
            return_value=TransactionResult(
                success=False, tx_hash=None, chain=chain_id, error="stub",
            )
        )
        await executor.execute(
            "blockclaw_swap_token",
            chain="solana", from_token="USDC", to_token="SOL", amount=5.0,
        )
        call_args = client.swap.call_args
        token_amount = call_args[0][3]  # 4th positional arg
        assert token_amount.decimals == 6
        assert token_amount.amount == 5_000_000


class TestX402PayResponseBody:
    @pytest.fixture
    def executor(self):
        wm = WalletManager()
        wm.add_wallet(SoftwareWallet(chain=ChainId.SOLANA))
        reg = ChainRegistry()
        reg.register(ChainId.SOLANA, SolanaChainClient)
        return ToolExecutor(chain_registry=reg, wallet_manager=wm)

    @pytest.mark.asyncio
    async def test_x402_pay_returns_json_body(self, executor):
        """x402_pay should include JSON response body in result."""
        mock_response = httpx.Response(
            status_code=200,
            json={"data": "premium content", "score": 42},
            headers={"content-type": "application/json"},
            request=httpx.Request("GET", "https://api.example.com/data"),
        )
        mock_client = MagicMock()
        mock_client.request = AsyncMock(return_value=mock_response)
        with patch.object(executor, "_get_x402_client", return_value=mock_client):
            result = await executor.execute("blockclaw_x402_pay", url="https://api.example.com/data")
        assert "premium content" in result
        assert "42" in result

    @pytest.mark.asyncio
    async def test_x402_pay_returns_text_body(self, executor):
        """x402_pay should include text response body in result."""
        mock_response = httpx.Response(
            status_code=200,
            text="Hello premium world",
            headers={"content-type": "text/plain"},
            request=httpx.Request("GET", "https://api.example.com/text"),
        )
        mock_client = MagicMock()
        mock_client.request = AsyncMock(return_value=mock_response)
        with patch.object(executor, "_get_x402_client", return_value=mock_client):
            result = await executor.execute("blockclaw_x402_pay", url="https://api.example.com/text")
        assert "Hello premium world" in result

    @pytest.mark.asyncio
    async def test_x402_pay_truncates_large_body(self, executor):
        """Very large responses should be truncated."""
        large_text = "x" * 10000
        mock_response = httpx.Response(
            status_code=200,
            text=large_text,
            headers={"content-type": "text/plain"},
            request=httpx.Request("GET", "https://api.example.com/large"),
        )
        mock_client = MagicMock()
        mock_client.request = AsyncMock(return_value=mock_response)
        with patch.object(executor, "_get_x402_client", return_value=mock_client):
            result = await executor.execute("blockclaw_x402_pay", url="https://api.example.com/large")
        assert "truncated" in result.lower()
        assert len(result) < 10000
