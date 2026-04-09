"""Tests for x402 tool definitions and executor routing."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from blockclaw.chains.registry import ChainRegistry
from blockclaw.chains.solana.client import SolanaChainClient
from blockclaw.tools.definitions import (
    ALL_TOOLS,
    X402_PAY,
    X402_POLICY,
    X402_VERIFY,
    ToolDefinition,
)
from blockclaw.tools.executor import ToolExecutor
from blockclaw.types import ChainId, TokenAmount
from blockclaw.wallet.manager import WalletManager
from blockclaw.wallet.software import SoftwareWallet
from blockclaw.x402.types import VerificationResult, X402PaymentReceipt

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def wallet_manager():
    """WalletManager with a Solana wallet registered."""
    wm = WalletManager()
    wm.add_wallet(SoftwareWallet(chain=ChainId.SOLANA))
    return wm


@pytest.fixture
def chain_registry():
    """ChainRegistry with Solana registered."""
    reg = ChainRegistry()
    reg.register(ChainId.SOLANA, SolanaChainClient)
    return reg


@pytest.fixture
def executor(chain_registry, wallet_manager):
    """ToolExecutor with Solana chain and wallet, no RPCManager."""
    return ToolExecutor(
        chain_registry=chain_registry,
        wallet_manager=wallet_manager,
    )


# ===========================================================================
# Tool definitions
# ===========================================================================


class TestX402ToolDefinitions:
    """Verify x402 tool definitions are present and well-formed."""

    def test_x402_pay_in_all_tools(self):
        names = [t.name for t in ALL_TOOLS]
        assert "blockclaw_x402_pay" in names

    def test_x402_verify_in_all_tools(self):
        names = [t.name for t in ALL_TOOLS]
        assert "blockclaw_x402_verify" in names

    def test_x402_policy_in_all_tools(self):
        names = [t.name for t in ALL_TOOLS]
        assert "blockclaw_x402_policy" in names

    def test_x402_tools_are_tool_definitions(self):
        for tool in (X402_PAY, X402_VERIFY, X402_POLICY):
            assert isinstance(tool, ToolDefinition)

    def test_x402_tools_category(self):
        for tool in (X402_PAY, X402_VERIFY, X402_POLICY):
            assert tool.category == "x402"

    # -- blockclaw_x402_pay parameters --

    def test_x402_pay_url_required(self):
        url_param = _find_param(X402_PAY, "url")
        assert url_param.required is True
        assert url_param.type == "string"

    def test_x402_pay_method_optional(self):
        method_param = _find_param(X402_PAY, "method")
        assert method_param.required is False
        assert method_param.default == "GET"

    def test_x402_pay_force_approve_optional(self):
        param = _find_param(X402_PAY, "force_approve")
        assert param.required is False
        assert param.type == "boolean"
        assert param.default is False

    # -- blockclaw_x402_verify parameters --

    def test_x402_verify_payment_token_required(self):
        param = _find_param(X402_VERIFY, "payment_token")
        assert param.required is True
        assert param.type == "string"

    def test_x402_verify_chain_required_with_enum(self):
        param = _find_param(X402_VERIFY, "chain")
        assert param.required is True
        assert param.enum is not None
        assert "solana" in param.enum
        assert "ethereum" in param.enum

    def test_x402_verify_recipient_required(self):
        param = _find_param(X402_VERIFY, "recipient")
        assert param.required is True

    def test_x402_verify_min_amount_required(self):
        param = _find_param(X402_VERIFY, "min_amount")
        assert param.required is True
        assert param.type == "number"

    def test_x402_verify_token_optional(self):
        param = _find_param(X402_VERIFY, "token")
        assert param.required is False
        assert param.default == "USDC"

    # -- blockclaw_x402_policy parameters --

    def test_x402_policy_action_required_with_enum(self):
        param = _find_param(X402_POLICY, "action")
        assert param.required is True
        assert param.enum == ["view", "update"]

    def test_x402_policy_max_auto_optional(self):
        param = _find_param(X402_POLICY, "max_auto_amount_usd")
        assert param.required is False
        assert param.type == "number"

    def test_x402_policy_allowed_domains_optional(self):
        param = _find_param(X402_POLICY, "allowed_domains")
        assert param.required is False
        assert param.type == "string"

    def test_x402_policy_blocked_domains_optional(self):
        param = _find_param(X402_POLICY, "blocked_domains")
        assert param.required is False
        assert param.type == "string"


# ===========================================================================
# Executor routing
# ===========================================================================


class TestX402ExecutorRouting:
    """Verify x402 tools are registered in the executor's handler map."""

    def test_x402_pay_in_available_tools(self, executor):
        assert "blockclaw_x402_pay" in executor.available_tools

    def test_x402_verify_in_available_tools(self, executor):
        assert "blockclaw_x402_verify" in executor.available_tools

    def test_x402_policy_in_available_tools(self, executor):
        assert "blockclaw_x402_policy" in executor.available_tools

    @pytest.mark.asyncio
    async def test_unknown_tool_raises(self, executor):
        from blockclaw.errors import ToolNotFoundError

        with pytest.raises(ToolNotFoundError):
            await executor.execute("blockclaw_x402_nonexistent")


# ===========================================================================
# _x402_pay handler
# ===========================================================================


class TestX402PayHandler:
    """Test the _x402_pay executor handler."""

    @pytest.mark.asyncio
    async def test_pay_success_200(self, executor):
        """Normal 200 response — no payment needed."""
        mock_response = httpx.Response(200, content=b"OK")
        mock_client = AsyncMock()
        mock_client.request.return_value = mock_response

        with patch.object(executor, "_get_x402_client", return_value=mock_client):
            result = await executor.execute(
                "blockclaw_x402_pay", url="https://api.example.com/data"
            )

        assert "200" in result
        assert "api.example.com" in result
        mock_client.request.assert_awaited_once_with("GET", "https://api.example.com/data")

    @pytest.mark.asyncio
    async def test_pay_with_custom_method(self, executor):
        """Verify the HTTP method is forwarded correctly."""
        mock_response = httpx.Response(200, content=b"created")
        mock_client = AsyncMock()
        mock_client.request.return_value = mock_response

        with patch.object(executor, "_get_x402_client", return_value=mock_client):
            result = await executor.execute(
                "blockclaw_x402_pay",
                url="https://api.example.com/data",
                method="POST",
            )

        assert "200" in result
        mock_client.request.assert_awaited_once_with("POST", "https://api.example.com/data")

    @pytest.mark.asyncio
    async def test_pay_handles_payment_error(self, executor):
        """When X402Client raises, the handler returns an error message."""
        from blockclaw.errors import X402PaymentDeniedError

        mock_client = AsyncMock()
        mock_client.request.side_effect = X402PaymentDeniedError(
            "https://api.example.com", reason="policy denied"
        )

        with patch.object(executor, "_get_x402_client", return_value=mock_client):
            result = await executor.execute(
                "blockclaw_x402_pay", url="https://api.example.com"
            )

        assert "failed" in result
        assert "api.example.com" in result

    @pytest.mark.asyncio
    async def test_pay_force_approve_passes_flag(self, executor):
        """force_approve=True should be forwarded to _get_x402_client."""
        mock_response = httpx.Response(200, content=b"OK")
        mock_client = AsyncMock()
        mock_client.request.return_value = mock_response

        with patch.object(executor, "_get_x402_client", return_value=mock_client) as mock_get:
            await executor.execute(
                "blockclaw_x402_pay",
                url="https://api.example.com",
                force_approve=True,
            )

        mock_get.assert_called_once_with(force_approve=True)

    @pytest.mark.asyncio
    async def test_pay_force_approve_false_by_default(self, executor):
        """Default force_approve is False."""
        mock_response = httpx.Response(200, content=b"OK")
        mock_client = AsyncMock()
        mock_client.request.return_value = mock_response

        with patch.object(executor, "_get_x402_client", return_value=mock_client) as mock_get:
            await executor.execute(
                "blockclaw_x402_pay", url="https://api.example.com"
            )

        mock_get.assert_called_once_with(force_approve=False)


# ===========================================================================
# _x402_verify handler
# ===========================================================================


class TestX402VerifyHandler:
    """Test the _x402_verify executor handler."""

    @pytest.mark.asyncio
    async def test_verify_valid_payment(self, executor):
        """Successful verification returns receipt details."""
        mock_receipt = MagicMock(spec=X402PaymentReceipt)
        mock_receipt.tx_hash = "abc123"
        mock_receipt.chain = ChainId.SOLANA
        mock_receipt.recipient = "RecipientAddr"

        mock_result = VerificationResult(valid=True, receipt=mock_receipt)
        mock_verifier = AsyncMock()
        mock_verifier.verify_payment.return_value = mock_result

        with patch.object(executor, "_get_x402_verifier", return_value=mock_verifier):
            result = await executor.execute(
                "blockclaw_x402_verify",
                payment_token="abc123",
                chain="solana",
                recipient="RecipientAddr",
                min_amount=1.0,
                token="USDC",
            )

        assert "verified" in result.lower()
        assert "abc123" in result
        assert "RecipientAddr" in result
        mock_verifier.verify_payment.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_verify_invalid_payment(self, executor):
        """Failed verification returns error message."""
        mock_result = VerificationResult(valid=False, error="double spend detected")
        mock_verifier = AsyncMock()
        mock_verifier.verify_payment.return_value = mock_result

        with patch.object(executor, "_get_x402_verifier", return_value=mock_verifier):
            result = await executor.execute(
                "blockclaw_x402_verify",
                payment_token="bad_hash",
                chain="solana",
                recipient="RecipientAddr",
                min_amount=1.0,
            )

        assert "failed" in result.lower()
        assert "double spend" in result

    @pytest.mark.asyncio
    async def test_verify_uses_correct_decimals_for_usdc(self, executor):
        """USDC should use 6 decimals."""
        mock_result = VerificationResult(valid=True, receipt=MagicMock(
            tx_hash="tx1", chain=ChainId.SOLANA, recipient="Addr"
        ))
        mock_verifier = AsyncMock()
        mock_verifier.verify_payment.return_value = mock_result

        with patch.object(executor, "_get_x402_verifier", return_value=mock_verifier):
            await executor.execute(
                "blockclaw_x402_verify",
                payment_token="tx1",
                chain="solana",
                recipient="Addr",
                min_amount=5.0,
                token="USDC",
            )

        call_args = mock_verifier.verify_payment.call_args
        min_amount_arg: TokenAmount = call_args.kwargs["min_amount"]
        assert min_amount_arg.decimals == 6
        assert min_amount_arg.amount == 5_000_000  # 5.0 * 10^6

    @pytest.mark.asyncio
    async def test_verify_uses_correct_decimals_for_sol(self, executor):
        """SOL on Solana should use 9 decimals."""
        mock_result = VerificationResult(valid=True, receipt=MagicMock(
            tx_hash="tx1", chain=ChainId.SOLANA, recipient="Addr"
        ))
        mock_verifier = AsyncMock()
        mock_verifier.verify_payment.return_value = mock_result

        with patch.object(executor, "_get_x402_verifier", return_value=mock_verifier):
            await executor.execute(
                "blockclaw_x402_verify",
                payment_token="tx1",
                chain="solana",
                recipient="Addr",
                min_amount=2.0,
                token="SOL",
            )

        call_args = mock_verifier.verify_payment.call_args
        min_amount_arg: TokenAmount = call_args.kwargs["min_amount"]
        assert min_amount_arg.decimals == 9
        assert min_amount_arg.amount == 2_000_000_000  # 2.0 * 10^9

    @pytest.mark.asyncio
    async def test_verify_default_token_is_usdc(self, executor):
        """When token is omitted, default is USDC."""
        mock_result = VerificationResult(valid=True, receipt=MagicMock(
            tx_hash="tx1", chain=ChainId.SOLANA, recipient="Addr"
        ))
        mock_verifier = AsyncMock()
        mock_verifier.verify_payment.return_value = mock_result

        with patch.object(executor, "_get_x402_verifier", return_value=mock_verifier):
            await executor.execute(
                "blockclaw_x402_verify",
                payment_token="tx1",
                chain="solana",
                recipient="Addr",
                min_amount=1.0,
            )

        call_args = mock_verifier.verify_payment.call_args
        min_amount_arg: TokenAmount = call_args.kwargs["min_amount"]
        assert min_amount_arg.symbol == "USDC"


# ===========================================================================
# _x402_policy handler
# ===========================================================================


class TestX402PolicyHandler:
    """Test the _x402_policy_handler executor handler."""

    @pytest.mark.asyncio
    async def test_policy_view(self, executor):
        """View action returns current policy state."""
        result = await executor.execute("blockclaw_x402_policy", action="view")
        assert "max_auto_amount_usd=" in result
        assert "max_total_amount_usd=" in result
        assert "allowed_domains=" in result
        assert "blocked_domains=" in result

    @pytest.mark.asyncio
    async def test_policy_view_default_values(self, executor):
        """Default policy values are sane."""
        result = await executor.execute("blockclaw_x402_policy", action="view")
        # Default max_auto_amount_usd is 1.0
        assert "max_auto_amount_usd=1.0" in result

    @pytest.mark.asyncio
    async def test_policy_update_max_auto(self, executor):
        """Update max_auto_amount_usd."""
        result = await executor.execute(
            "blockclaw_x402_policy", action="update", max_auto_amount_usd=5.0
        )
        assert "updated" in result.lower()
        assert "max_auto_amount_usd=5.0" in result

    @pytest.mark.asyncio
    async def test_policy_update_allowed_domains(self, executor):
        """Update allowed_domains from comma-separated string."""
        result = await executor.execute(
            "blockclaw_x402_policy",
            action="update",
            allowed_domains="api.example.com, data.example.com",
        )
        assert "updated" in result.lower()
        assert "api.example.com" in result
        assert "data.example.com" in result

    @pytest.mark.asyncio
    async def test_policy_update_blocked_domains(self, executor):
        """Update blocked_domains from comma-separated string."""
        result = await executor.execute(
            "blockclaw_x402_policy",
            action="update",
            blocked_domains="evil.com, scam.org",
        )
        assert "updated" in result.lower()
        assert "evil.com" in result
        assert "scam.org" in result

    @pytest.mark.asyncio
    async def test_policy_update_persists_across_view(self, executor):
        """Policy changes persist between calls."""
        await executor.execute(
            "blockclaw_x402_policy", action="update", max_auto_amount_usd=10.0
        )
        result = await executor.execute("blockclaw_x402_policy", action="view")
        assert "max_auto_amount_usd=10.0" in result

    @pytest.mark.asyncio
    async def test_policy_unknown_action(self, executor):
        """Unknown action returns informative error message."""
        result = await executor.execute("blockclaw_x402_policy", action="delete")
        assert "Unknown" in result

    @pytest.mark.asyncio
    async def test_policy_update_clears_domains_with_empty_string(self, executor):
        """Setting allowed_domains to empty string clears the whitelist."""
        # First set some domains
        await executor.execute(
            "blockclaw_x402_policy",
            action="update",
            allowed_domains="example.com",
        )
        # Then clear
        result = await executor.execute(
            "blockclaw_x402_policy", action="update", allowed_domains=""
        )
        assert "allowed_domains=[all]" in result


# ===========================================================================
# Integration: lazy init
# ===========================================================================


class TestX402LazyInit:
    """Verify lazy initialization of x402 components."""

    def test_x402_client_not_created_at_init(self, executor):
        assert executor._x402_client is None

    def test_x402_verifier_not_created_at_init(self, executor):
        assert executor._x402_verifier is None

    def test_x402_policy_not_created_at_init(self, executor):
        assert executor._x402_policy is None

    def test_get_payment_policy_creates_on_first_call(self, executor):
        policy = executor._get_payment_policy()
        assert policy is not None
        assert executor._x402_policy is policy

    def test_get_payment_policy_returns_same_instance(self, executor):
        p1 = executor._get_payment_policy()
        p2 = executor._get_payment_policy()
        assert p1 is p2

    def test_get_policy_evaluator_creates_on_first_call(self, executor):
        evaluator = executor._get_policy_evaluator()
        assert evaluator is not None
        assert executor._x402_evaluator is evaluator

    def test_get_x402_verifier_creates_rpc_manager_if_none(self, executor):
        """If no RPCManager was injected, _get_x402_verifier creates one."""
        assert executor._rpc_manager is None
        verifier = executor._get_x402_verifier()
        assert verifier is not None
        assert executor._x402_verifier is verifier

    def test_get_x402_client_caches(self, executor):
        """Default (non-force_approve) client is cached."""
        c1 = executor._get_x402_client()
        c2 = executor._get_x402_client()
        assert c1 is c2

    def test_get_x402_client_force_approve_not_cached(self, executor):
        """force_approve clients are not cached — each call creates a new one."""
        c1 = executor._get_x402_client(force_approve=True)
        c2 = executor._get_x402_client(force_approve=True)
        assert c1 is not c2

    def test_get_x402_client_force_approve_does_not_overwrite_cache(self, executor):
        """Requesting a force_approve client should not affect the cached default."""
        default = executor._get_x402_client()
        _ = executor._get_x402_client(force_approve=True)
        assert executor._x402_client is default


# ===========================================================================
# Helpers
# ===========================================================================


def _find_param(tool: ToolDefinition, name: str):
    """Find a ToolParameter by name in a ToolDefinition, or fail."""
    matches = [p for p in tool.parameters if p.name == name]
    assert len(matches) == 1, f"Expected 1 param named '{name}' in {tool.name}, got {len(matches)}"
    return matches[0]
