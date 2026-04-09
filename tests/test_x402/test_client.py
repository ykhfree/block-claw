"""Tests for X402Client — HTTP 402 payment flow."""
from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import httpx
import pytest

from blockclaw.chains.base_client import ChainClient
from blockclaw.chains.registry import ChainRegistry
from blockclaw.errors import X402PaymentDeniedError, X402PaymentFailedError
from blockclaw.types import ChainId, Network, TokenAmount, TransactionInfo, TransactionResult
from blockclaw.wallet.base import BaseWallet
from blockclaw.wallet.manager import WalletManager
from blockclaw.x402.client import X402Client
from blockclaw.x402.policy import PaymentPolicy
from blockclaw.x402.types import X402PaymentDetails

# ---------------------------------------------------------------------------
# Fakes — satisfy Protocols without real blockchain deps
# ---------------------------------------------------------------------------


class FakeWallet:
    """Minimal wallet for testing — satisfies BaseWallet Protocol."""

    def __init__(self, chain: ChainId, address: str = "0xPayer") -> None:
        self._chain = chain
        self._address = address

    @property
    def chain(self) -> ChainId:
        return self._chain

    @property
    def is_hardware(self) -> bool:
        return False

    def get_address(self) -> str:
        return self._address

    def sign_transaction(self, transaction: Any) -> bytes:
        return b"fake_sig"


class FakeChainClient:
    """Minimal chain client for testing — satisfies ChainClient Protocol."""

    def __init__(
        self,
        chain_id: ChainId = ChainId.ETHEREUM,
        *,
        tx_result: TransactionResult | None = None,
    ) -> None:
        self._chain_id = chain_id
        self._tx_result = tx_result or TransactionResult(
            success=True,
            tx_hash="0xFakeTxHash123",
            chain=chain_id,
        )
        # Track calls for assertions
        self.send_calls: list[tuple[Any, str, TokenAmount]] = []

    @property
    def chain_id(self) -> ChainId:
        return self._chain_id

    async def get_balance(self, address: str, token: str = "native") -> TokenAmount:
        return TokenAmount(amount=0, decimals=18, symbol="ETH")

    async def get_token_balance(self, address: str, token_mint: str) -> TokenAmount:
        return TokenAmount(amount=0, decimals=18, symbol="ETH")

    async def send_transaction(
        self, wallet: BaseWallet, to: str, amount: TokenAmount
    ) -> TransactionResult:
        self.send_calls.append((wallet, to, amount))
        return self._tx_result

    async def swap(
        self, wallet: BaseWallet, from_token: str, to_token: str, amount: TokenAmount
    ) -> TransactionResult:
        return TransactionResult(success=False, tx_hash=None, chain=self._chain_id, error="stub")

    async def get_transaction(self, tx_hash: str) -> TransactionInfo:
        return TransactionInfo(
            tx_hash=tx_hash,
            chain=self._chain_id,
            sender="0xSender",
            recipient="0xRecipient",
            amount=TokenAmount(amount=0, decimals=18, symbol="ETH"),
            success=True,
            confirmations=0,
            finalized=False,
        )


# Verify fakes satisfy protocols
assert isinstance(FakeWallet(ChainId.ETHEREUM), BaseWallet)
assert isinstance(FakeChainClient(), ChainClient)

# ---------------------------------------------------------------------------
# 402 response body factory
# ---------------------------------------------------------------------------

_DEFAULT_402_BODY = {
    "recipient": "0xRecipient",
    "chain": "ethereum",
    "token": "USDC",
    "amount": {"amount": 1_000_000, "decimals": 6, "symbol": "USDC"},
    "network": "mainnet",
    "memo": "test payment",
}


def _make_402_body(**overrides) -> dict:
    """Build a 402 response body with optional overrides."""
    body = {**_DEFAULT_402_BODY, **overrides}
    return body


# ---------------------------------------------------------------------------
# httpx transport helpers
# ---------------------------------------------------------------------------


def _mock_transport(handler):
    """Build an httpx.MockTransport from a sync/async handler.

    The handler receives an httpx.Request and returns an httpx.Response.
    """
    return httpx.MockTransport(handler)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def fake_chain_client():
    return FakeChainClient(chain_id=ChainId.ETHEREUM)


@pytest.fixture
def chain_registry(fake_chain_client):
    reg = ChainRegistry()
    reg.register(ChainId.ETHEREUM, lambda: fake_chain_client)
    # Pre-instantiate so the fixture instance is used
    reg.get(ChainId.ETHEREUM)
    return reg


@pytest.fixture
def wallet_manager():
    wm = WalletManager()
    wm.add_wallet(FakeWallet(ChainId.ETHEREUM, "0xPayer"))
    return wm


# ---------------------------------------------------------------------------
# Unit tests
# ---------------------------------------------------------------------------


class TestNon402Request:
    """When the server responds with a non-402 status, pass through as-is."""

    @pytest.mark.asyncio
    async def test_200_passes_through(self, chain_registry, wallet_manager):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"data": "ok"})

        client = X402Client(
            chain_registry=chain_registry,
            wallet_manager=wallet_manager,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )
        resp = await client.request("GET", "https://api.example.com/resource")
        assert resp.status_code == 200
        assert resp.json() == {"data": "ok"}

    @pytest.mark.asyncio
    async def test_500_passes_through(self, chain_registry, wallet_manager):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(500, text="server error")

        client = X402Client(
            chain_registry=chain_registry,
            wallet_manager=wallet_manager,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )
        resp = await client.request("GET", "https://api.example.com/resource")
        assert resp.status_code == 500

    @pytest.mark.asyncio
    async def test_404_passes_through(self, chain_registry, wallet_manager):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(404, text="not found")

        client = X402Client(
            chain_registry=chain_registry,
            wallet_manager=wallet_manager,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )
        resp = await client.request("GET", "https://api.example.com/missing")
        assert resp.status_code == 404


class TestAutoPayFlow:
    """402 → AUTO_PAY → payment → retry with X-PAYMENT-TOKEN."""

    @pytest.mark.asyncio
    async def test_402_auto_pay_retry(self, chain_registry, wallet_manager):
        call_count = {"n": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            call_count["n"] += 1
            if call_count["n"] == 1:
                # First call: return 402
                return httpx.Response(
                    402, json=_make_402_body()
                )
            # Second call: payment accepted
            return httpx.Response(200, json={"premium": True})

        policy = PaymentPolicy(max_auto_amount_usd=5.0)
        client = X402Client(
            chain_registry=chain_registry,
            wallet_manager=wallet_manager,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )
        resp = await client.request("GET", "https://api.example.com/premium")

        assert resp.status_code == 200
        assert resp.json() == {"premium": True}
        assert call_count["n"] == 2

    @pytest.mark.asyncio
    async def test_retry_includes_payment_token_header(self, chain_registry, wallet_manager):
        captured_headers: list[dict] = []

        def handler(request: httpx.Request) -> httpx.Response:
            captured_headers.append(dict(request.headers))
            if len(captured_headers) == 1:
                return httpx.Response(402, json=_make_402_body())
            return httpx.Response(200, json={"ok": True})

        policy = PaymentPolicy(max_auto_amount_usd=5.0)
        client = X402Client(
            chain_registry=chain_registry,
            wallet_manager=wallet_manager,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )
        await client.request("GET", "https://api.example.com/premium")

        # First request has no payment header
        assert "x-payment-token" not in captured_headers[0]
        # Retry request has the payment proof
        assert captured_headers[1]["x-payment-token"] == "0xFakeTxHash123"

    @pytest.mark.asyncio
    async def test_auto_pay_calls_send_transaction(
        self, chain_registry, wallet_manager, fake_chain_client
    ):
        call_count = {"n": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            call_count["n"] += 1
            if call_count["n"] == 1:
                return httpx.Response(402, json=_make_402_body())
            return httpx.Response(200, json={"ok": True})

        policy = PaymentPolicy(max_auto_amount_usd=5.0)
        client = X402Client(
            chain_registry=chain_registry,
            wallet_manager=wallet_manager,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )
        await client.request("GET", "https://api.example.com/premium")

        # Verify send_transaction was called with correct args
        assert len(fake_chain_client.send_calls) == 1
        wallet, to, amount = fake_chain_client.send_calls[0]
        assert wallet.get_address() == "0xPayer"
        assert to == "0xRecipient"
        assert amount.amount == 1_000_000
        assert amount.decimals == 6
        assert amount.symbol == "USDC"

    @pytest.mark.asyncio
    async def test_auto_pay_preserves_existing_headers(self, chain_registry, wallet_manager):
        """Existing headers from kwargs are preserved in the retry request."""
        captured_headers: list[dict] = []

        def handler(request: httpx.Request) -> httpx.Response:
            captured_headers.append(dict(request.headers))
            if len(captured_headers) == 1:
                return httpx.Response(402, json=_make_402_body())
            return httpx.Response(200)

        policy = PaymentPolicy(max_auto_amount_usd=5.0)
        client = X402Client(
            chain_registry=chain_registry,
            wallet_manager=wallet_manager,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )
        await client.request(
            "GET",
            "https://api.example.com/premium",
            headers={"Authorization": "Bearer token123"},
        )

        # Retry should include both auth header and payment token
        retry = captured_headers[1]
        assert retry["authorization"] == "Bearer token123"
        assert retry["x-payment-token"] == "0xFakeTxHash123"


class TestRequireApprovalFlow:
    """402 → REQUIRE_APPROVAL → callback → pay/deny."""

    @pytest.mark.asyncio
    async def test_approval_accepted_pays_and_retries(self, chain_registry, wallet_manager):
        call_count = {"n": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            call_count["n"] += 1
            if call_count["n"] == 1:
                return httpx.Response(402, json=_make_402_body())
            return httpx.Response(200, json={"approved": True})

        callback = AsyncMock(return_value=True)
        # Policy: amount 1.0 > max_auto 0.5 → REQUIRE_APPROVAL
        policy = PaymentPolicy(max_auto_amount_usd=0.5, require_approval_above_usd=0.5)
        client = X402Client(
            chain_registry=chain_registry,
            wallet_manager=wallet_manager,
            policy=policy,
            approval_callback=callback,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )
        resp = await client.request("GET", "https://api.example.com/premium")

        assert resp.status_code == 200
        callback.assert_awaited_once()
        # Verify the callback received correct payment details
        details_arg = callback.call_args[0][0]
        assert isinstance(details_arg, X402PaymentDetails)
        assert details_arg.recipient == "0xRecipient"
        assert details_arg.chain is ChainId.ETHEREUM

    @pytest.mark.asyncio
    async def test_approval_denied_raises(self, chain_registry, wallet_manager):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(402, json=_make_402_body())

        callback = AsyncMock(return_value=False)
        policy = PaymentPolicy(max_auto_amount_usd=0.5, require_approval_above_usd=0.5)
        client = X402Client(
            chain_registry=chain_registry,
            wallet_manager=wallet_manager,
            policy=policy,
            approval_callback=callback,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )
        with pytest.raises(X402PaymentDeniedError, match="user denied payment"):
            await client.request("GET", "https://api.example.com/premium")

        callback.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_no_callback_raises_denied(self, chain_registry, wallet_manager):
        """REQUIRE_APPROVAL without a callback → denied."""
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(402, json=_make_402_body())

        policy = PaymentPolicy(max_auto_amount_usd=0.5, require_approval_above_usd=0.5)
        client = X402Client(
            chain_registry=chain_registry,
            wallet_manager=wallet_manager,
            policy=policy,
            approval_callback=None,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )
        with pytest.raises(X402PaymentDeniedError, match="no callback provided"):
            await client.request("GET", "https://api.example.com/premium")


class TestDenyFlow:
    """402 → DENY → X402PaymentDeniedError."""

    @pytest.mark.asyncio
    async def test_policy_deny_raises(self, chain_registry, wallet_manager):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(402, json=_make_402_body())

        # Block the domain entirely
        policy = PaymentPolicy(blocked_domains={"api.example.com"})
        client = X402Client(
            chain_registry=chain_registry,
            wallet_manager=wallet_manager,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )
        with pytest.raises(X402PaymentDeniedError, match="policy denied"):
            await client.request("GET", "https://api.example.com/premium")

    @pytest.mark.asyncio
    async def test_chain_not_allowed_deny(self, chain_registry, wallet_manager):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(402, json=_make_402_body(chain="ethereum"))

        # Only allow Solana
        policy = PaymentPolicy(allowed_chains={ChainId.SOLANA})
        client = X402Client(
            chain_registry=chain_registry,
            wallet_manager=wallet_manager,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )
        with pytest.raises(X402PaymentDeniedError, match="policy denied"):
            await client.request("GET", "https://api.example.com/premium")

    @pytest.mark.asyncio
    async def test_cumulative_limit_deny(self, chain_registry, wallet_manager):
        """Cumulative spending limit exceeded → DENY."""
        call_count = {"n": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            call_count["n"] += 1
            if "x-payment-token" not in request.headers:
                return httpx.Response(402, json=_make_402_body())
            return httpx.Response(200)

        # max_total = 0.5 USD, amount = 1.0 USD → deny
        policy = PaymentPolicy(max_total_amount_usd=0.5, max_auto_amount_usd=5.0)
        client = X402Client(
            chain_registry=chain_registry,
            wallet_manager=wallet_manager,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )
        with pytest.raises(X402PaymentDeniedError, match="policy denied"):
            await client.request("GET", "https://api.example.com/premium")


class TestBadResponseParsing:
    """402 with invalid body → X402PaymentFailedError."""

    @pytest.mark.asyncio
    async def test_non_json_body_raises(self, chain_registry, wallet_manager):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(402, text="not json at all")

        client = X402Client(
            chain_registry=chain_registry,
            wallet_manager=wallet_manager,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )
        with pytest.raises(X402PaymentFailedError, match="invalid JSON"):
            await client.request("GET", "https://api.example.com/premium")

    @pytest.mark.asyncio
    async def test_missing_required_field_raises(self, chain_registry, wallet_manager):
        def handler(request: httpx.Request) -> httpx.Response:
            # Missing 'amount' field
            body = {"recipient": "0x...", "chain": "ethereum"}
            return httpx.Response(402, json=body)

        client = X402Client(
            chain_registry=chain_registry,
            wallet_manager=wallet_manager,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )
        with pytest.raises(X402PaymentFailedError, match="malformed"):
            await client.request("GET", "https://api.example.com/premium")

    @pytest.mark.asyncio
    async def test_invalid_chain_value_raises(self, chain_registry, wallet_manager):
        def handler(request: httpx.Request) -> httpx.Response:
            body = _make_402_body(chain="nonexistent_chain")
            return httpx.Response(402, json=body)

        client = X402Client(
            chain_registry=chain_registry,
            wallet_manager=wallet_manager,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )
        with pytest.raises(X402PaymentFailedError, match="malformed"):
            await client.request("GET", "https://api.example.com/premium")

    @pytest.mark.asyncio
    async def test_invalid_amount_type_raises(self, chain_registry, wallet_manager):
        def handler(request: httpx.Request) -> httpx.Response:
            body = _make_402_body(amount="not_a_dict")
            return httpx.Response(402, json=body)

        client = X402Client(
            chain_registry=chain_registry,
            wallet_manager=wallet_manager,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )
        with pytest.raises(X402PaymentFailedError, match="malformed"):
            await client.request("GET", "https://api.example.com/premium")

    @pytest.mark.asyncio
    async def test_empty_json_object_raises(self, chain_registry, wallet_manager):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(402, json={})

        client = X402Client(
            chain_registry=chain_registry,
            wallet_manager=wallet_manager,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )
        with pytest.raises(X402PaymentFailedError, match="malformed"):
            await client.request("GET", "https://api.example.com/premium")


class TestPaymentFailure:
    """On-chain payment fails → X402PaymentFailedError."""

    @pytest.mark.asyncio
    async def test_send_transaction_fails(self, wallet_manager):
        failing_client = FakeChainClient(
            chain_id=ChainId.ETHEREUM,
            tx_result=TransactionResult(
                success=False,
                tx_hash=None,
                chain=ChainId.ETHEREUM,
                error="insufficient funds",
            ),
        )
        reg = ChainRegistry()
        reg.register(ChainId.ETHEREUM, lambda: failing_client)
        reg.get(ChainId.ETHEREUM)

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(402, json=_make_402_body())

        policy = PaymentPolicy(max_auto_amount_usd=5.0)
        client = X402Client(
            chain_registry=reg,
            wallet_manager=wallet_manager,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )
        with pytest.raises(X402PaymentFailedError, match="insufficient funds"):
            await client.request("GET", "https://api.example.com/premium")

    @pytest.mark.asyncio
    async def test_send_transaction_exception(self, wallet_manager):
        """ChainClient.send_transaction raises an exception."""

        class ExplodingClient(FakeChainClient):
            async def send_transaction(self, wallet, to, amount):
                raise RuntimeError("RPC connection lost")

        reg = ChainRegistry()
        reg.register(ChainId.ETHEREUM, lambda: ExplodingClient())
        reg.get(ChainId.ETHEREUM)

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(402, json=_make_402_body())

        policy = PaymentPolicy(max_auto_amount_usd=5.0)
        client = X402Client(
            chain_registry=reg,
            wallet_manager=wallet_manager,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )
        with pytest.raises(X402PaymentFailedError, match="transaction error"):
            await client.request("GET", "https://api.example.com/premium")

    @pytest.mark.asyncio
    async def test_no_wallet_for_chain(self, chain_registry):
        """No wallet registered for the chain in the 402 body."""
        # Empty wallet manager — no wallets at all
        empty_wm = WalletManager()

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(402, json=_make_402_body())

        policy = PaymentPolicy(max_auto_amount_usd=5.0)
        client = X402Client(
            chain_registry=chain_registry,
            wallet_manager=empty_wm,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )
        with pytest.raises(X402PaymentFailedError, match="no wallet"):
            await client.request("GET", "https://api.example.com/premium")

    @pytest.mark.asyncio
    async def test_chain_not_in_registry(self, wallet_manager):
        """Chain from 402 body is not registered in ChainRegistry."""
        # Registry has no chains
        empty_reg = ChainRegistry()

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(402, json=_make_402_body())

        policy = PaymentPolicy(max_auto_amount_usd=5.0)
        client = X402Client(
            chain_registry=empty_reg,
            wallet_manager=wallet_manager,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )
        with pytest.raises(X402PaymentFailedError, match="chain not supported"):
            await client.request("GET", "https://api.example.com/premium")


class TestParsing:
    """Verify 402 body parsing edge cases."""

    def test_expires_at_parsed(self):
        """expires_at ISO string is parsed into a datetime."""
        resp = httpx.Response(
            402,
            json=_make_402_body(expires_at="2026-04-09T12:00:00+00:00"),
        )
        details = X402Client._parse_payment_details(resp, "https://api.example.com/premium")
        assert details.expires_at is not None
        assert details.expires_at.year == 2026
        assert details.expires_at.month == 4
        assert details.expires_at.day == 9

    def test_parse_with_optional_memo(self):
        resp = httpx.Response(
            402,
            json=_make_402_body(memo="payment for API access"),
        )
        details = X402Client._parse_payment_details(resp, "https://example.com/api")
        assert details.memo == "payment for API access"

    def test_parse_without_memo(self):
        body = _make_402_body()
        body.pop("memo", None)
        resp = httpx.Response(402, json=body)
        details = X402Client._parse_payment_details(resp, "https://example.com/api")
        assert details.memo is None

    def test_parse_without_expires_at(self):
        body = _make_402_body()
        body.pop("expires_at", None)
        resp = httpx.Response(402, json=body)
        details = X402Client._parse_payment_details(resp, "https://example.com/api")
        assert details.expires_at is None

    def test_parse_resource_url_from_argument(self):
        """resource_url comes from the original URL, not the body."""
        resp = httpx.Response(402, json=_make_402_body())
        details = X402Client._parse_payment_details(resp, "https://my-service.com/data")
        assert details.resource_url == "https://my-service.com/data"

    def test_parse_defaults_network_to_mainnet(self):
        body = _make_402_body()
        body.pop("network", None)
        resp = httpx.Response(402, json=body)
        details = X402Client._parse_payment_details(resp, "https://example.com/api")
        assert details.network is Network.MAINNET

    def test_parse_token_defaults_to_amount_symbol(self):
        body = _make_402_body()
        body.pop("token", None)
        resp = httpx.Response(402, json=body)
        details = X402Client._parse_payment_details(resp, "https://example.com/api")
        assert details.token == "USDC"


class TestCumulativeTracking:
    """Verify that successful payments are tracked in the policy evaluator."""

    @pytest.mark.asyncio
    async def test_cumulative_spending_tracked(self, chain_registry, wallet_manager):
        """After a successful payment, cumulative spending prevents exceeding limit."""
        call_count = {"n": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            call_count["n"] += 1
            if "x-payment-token" not in request.headers:
                return httpx.Response(402, json=_make_402_body())
            return httpx.Response(200, json={"ok": True})

        # max_total = 1.5, each payment = 1.0 USDC
        policy = PaymentPolicy(max_auto_amount_usd=5.0, max_total_amount_usd=1.5)
        client = X402Client(
            chain_registry=chain_registry,
            wallet_manager=wallet_manager,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )

        # First request: 1.0 USDC → succeeds (1.0 <= 1.5)
        resp = await client.request("GET", "https://api.example.com/premium")
        assert resp.status_code == 200

        # Second request: 1.0 USDC → total would be 2.0 > 1.5 → DENY
        with pytest.raises(X402PaymentDeniedError, match="policy denied"):
            await client.request("GET", "https://api.example.com/premium2")


# ---------------------------------------------------------------------------
# Integration tests
# ---------------------------------------------------------------------------


class TestIntegration:
    """End-to-end integration scenarios."""

    @pytest.mark.asyncio
    async def test_full_auto_pay_lifecycle(self):
        """Complete flow: build client, hit 402, auto-pay, get resource."""
        fake_client = FakeChainClient(chain_id=ChainId.ETHEREUM)
        reg = ChainRegistry()
        reg.register(ChainId.ETHEREUM, lambda: fake_client)
        reg.get(ChainId.ETHEREUM)

        wm = WalletManager()
        wm.add_wallet(FakeWallet(ChainId.ETHEREUM, "0xMyAddr"))

        call_count = {"n": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            call_count["n"] += 1
            if call_count["n"] == 1:
                return httpx.Response(
                    402,
                    json={
                        "recipient": "0xServiceProvider",
                        "chain": "ethereum",
                        "token": "USDC",
                        "amount": {"amount": 500_000, "decimals": 6, "symbol": "USDC"},
                        "network": "mainnet",
                        "memo": "API access fee",
                    },
                )
            return httpx.Response(200, json={"secret": "data"})

        policy = PaymentPolicy(
            max_auto_amount_usd=1.0,
            max_total_amount_usd=10.0,
        )
        client = X402Client(
            chain_registry=reg,
            wallet_manager=wm,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )

        resp = await client.request("GET", "https://api.premium.com/data")

        assert resp.status_code == 200
        assert resp.json() == {"secret": "data"}
        assert call_count["n"] == 2
        assert len(fake_client.send_calls) == 1

        wallet, to, amount = fake_client.send_calls[0]
        assert wallet.get_address() == "0xMyAddr"
        assert to == "0xServiceProvider"
        assert amount.amount == 500_000
        assert amount.symbol == "USDC"

    @pytest.mark.asyncio
    async def test_full_approval_lifecycle(self):
        """Complete flow with REQUIRE_APPROVAL and user accepting."""
        fake_client = FakeChainClient(chain_id=ChainId.ETHEREUM)
        reg = ChainRegistry()
        reg.register(ChainId.ETHEREUM, lambda: fake_client)
        reg.get(ChainId.ETHEREUM)

        wm = WalletManager()
        wm.add_wallet(FakeWallet(ChainId.ETHEREUM, "0xMyAddr"))

        call_count = {"n": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            call_count["n"] += 1
            if call_count["n"] == 1:
                return httpx.Response(
                    402,
                    json={
                        "recipient": "0xExpensiveService",
                        "chain": "ethereum",
                        "token": "USDC",
                        "amount": {"amount": 5_000_000, "decimals": 6, "symbol": "USDC"},
                        "network": "mainnet",
                    },
                )
            return httpx.Response(200, json={"result": "expensive data"})

        callback = AsyncMock(return_value=True)
        policy = PaymentPolicy(
            max_auto_amount_usd=1.0,  # 5.0 > 1.0 → REQUIRE_APPROVAL
            max_total_amount_usd=100.0,
        )
        client = X402Client(
            chain_registry=reg,
            wallet_manager=wm,
            policy=policy,
            approval_callback=callback,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )

        resp = await client.request("GET", "https://api.premium.com/expensive")

        assert resp.status_code == 200
        assert resp.json() == {"result": "expensive data"}
        callback.assert_awaited_once()

        # Verify details passed to callback
        details = callback.call_args[0][0]
        assert details.amount.human_readable == 5.0
        assert details.recipient == "0xExpensiveService"

    @pytest.mark.asyncio
    async def test_multiple_chains(self):
        """Different 402 responses for different chains are handled correctly."""
        eth_client = FakeChainClient(
            chain_id=ChainId.ETHEREUM,
            tx_result=TransactionResult(
                success=True, tx_hash="0xEthTx", chain=ChainId.ETHEREUM
            ),
        )
        base_client = FakeChainClient(
            chain_id=ChainId.BASE,
            tx_result=TransactionResult(
                success=True, tx_hash="0xBaseTx", chain=ChainId.BASE
            ),
        )

        reg = ChainRegistry()
        reg.register(ChainId.ETHEREUM, lambda: eth_client)
        reg.register(ChainId.BASE, lambda: base_client)
        reg.get(ChainId.ETHEREUM)
        reg.get(ChainId.BASE)

        wm = WalletManager()
        wm.add_wallet(FakeWallet(ChainId.ETHEREUM, "0xEthWallet"))
        wm.add_wallet(FakeWallet(ChainId.BASE, "0xBaseWallet"))

        # First request: Ethereum chain
        eth_calls = {"n": 0}

        def eth_handler(request: httpx.Request) -> httpx.Response:
            eth_calls["n"] += 1
            if eth_calls["n"] == 1:
                return httpx.Response(
                    402,
                    json=_make_402_body(chain="ethereum", recipient="0xEthRecipient"),
                )
            return httpx.Response(200)

        policy = PaymentPolicy(max_auto_amount_usd=5.0, max_total_amount_usd=50.0)
        client = X402Client(
            chain_registry=reg,
            wallet_manager=wm,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(eth_handler)),
        )
        resp = await client.request("GET", "https://eth-api.example.com/data")
        assert resp.status_code == 200
        assert len(eth_client.send_calls) == 1
        assert eth_client.send_calls[0][0].get_address() == "0xEthWallet"


class TestExpiredChallenge:
    """402 with an expired expires_at → X402PaymentDeniedError before payment."""

    @pytest.mark.asyncio
    async def test_expired_challenge_raises_denied(self, chain_registry, wallet_manager):
        """expires_at 5 minutes in the past → raise X402PaymentDeniedError with 'expired'."""
        from datetime import timedelta

        past = (
            __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
            - timedelta(minutes=5)
        ).isoformat()

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(402, json=_make_402_body(expires_at=past))

        policy = PaymentPolicy(max_auto_amount_usd=5.0)
        client = X402Client(
            chain_registry=chain_registry,
            wallet_manager=wallet_manager,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )
        with pytest.raises(X402PaymentDeniedError, match="expired"):
            await client.request("GET", "https://api.example.com/premium")

    @pytest.mark.asyncio
    async def test_no_expires_at_continues_normally(self, chain_registry, wallet_manager):
        """No expires_at field → normal flow (no error raised from expiry check)."""
        call_count = {"n": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            call_count["n"] += 1
            if call_count["n"] == 1:
                body = _make_402_body()
                body.pop("expires_at", None)
                return httpx.Response(402, json=body)
            return httpx.Response(200, json={"ok": True})

        policy = PaymentPolicy(max_auto_amount_usd=5.0)
        client = X402Client(
            chain_registry=chain_registry,
            wallet_manager=wallet_manager,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )
        resp = await client.request("GET", "https://api.example.com/premium")
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_future_expires_at_continues_normally(self, chain_registry, wallet_manager):
        """expires_at 5 minutes in the future → normal flow (no error raised)."""
        from datetime import timedelta

        future = (
            __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
            + timedelta(minutes=5)
        ).isoformat()

        call_count = {"n": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            call_count["n"] += 1
            if call_count["n"] == 1:
                return httpx.Response(402, json=_make_402_body(expires_at=future))
            return httpx.Response(200, json={"ok": True})

        policy = PaymentPolicy(max_auto_amount_usd=5.0)
        client = X402Client(
            chain_registry=chain_registry,
            wallet_manager=wallet_manager,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )
        resp = await client.request("GET", "https://api.example.com/premium")
        assert resp.status_code == 200


class TestClientPriceFeedIntegration:
    """X402Client with a PriceFeed wired in for accurate USD evaluation."""

    @pytest.mark.asyncio
    async def test_stablecoin_uses_1_dollar_for_policy(self, chain_registry, wallet_manager):
        """0.5 USDC with StablecoinPriceFeed → auto-pay under $1 limit.

        The 402 body contains 0.5 USDC (human_readable=0.5).
        StablecoinPriceFeed resolves USDC → 1.0 USD/unit.
        effective USD = 0.5 * 1.0 = 0.5 < 1.0 limit → AUTO_PAY.
        """
        from blockclaw.x402.pricing import StablecoinPriceFeed

        call_count = {"n": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            call_count["n"] += 1
            if call_count["n"] == 1:
                # 0.5 USDC = 500_000 raw (6 decimals)
                return httpx.Response(
                    402,
                    json=_make_402_body(
                        amount={"amount": 500_000, "decimals": 6, "symbol": "USDC"},
                        token="USDC",
                    ),
                )
            return httpx.Response(200, json={"ok": True})

        policy = PaymentPolicy(
            max_auto_amount_usd=1.0,
            require_approval_above_usd=1.0,
            max_total_amount_usd=100.0,
        )
        client = X402Client(
            chain_registry=chain_registry,
            wallet_manager=wallet_manager,
            policy=policy,
            price_feed=StablecoinPriceFeed(),
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )
        resp = await client.request("GET", "https://api.example.com/premium")
        assert resp.status_code == 200
        assert call_count["n"] == 2  # 402 + retry

    @pytest.mark.asyncio
    async def test_no_price_feed_falls_back_to_human_readable(
        self, chain_registry, wallet_manager
    ):
        """Without a price_feed, human_readable is used directly (existing behavior)."""
        call_count = {"n": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            call_count["n"] += 1
            if call_count["n"] == 1:
                return httpx.Response(402, json=_make_402_body())
            return httpx.Response(200, json={"ok": True})

        # 1.0 USDC (human_readable) fits within 5.0 limit → AUTO_PAY without feed
        policy = PaymentPolicy(max_auto_amount_usd=5.0, require_approval_above_usd=5.0)
        client = X402Client(
            chain_registry=chain_registry,
            wallet_manager=wallet_manager,
            policy=policy,
            price_feed=None,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )
        resp = await client.request("GET", "https://api.example.com/premium")
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_unknown_token_feed_returns_none_falls_back(
        self, chain_registry, wallet_manager
    ):
        """If PriceFeed.get_usd_price returns None, fall back to human_readable."""
        from blockclaw.x402.pricing import StablecoinPriceFeed

        call_count = {"n": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            call_count["n"] += 1
            if call_count["n"] == 1:
                # ETH is not a stablecoin — feed returns None
                return httpx.Response(
                    402,
                    json=_make_402_body(
                        chain="ethereum",
                        token="ETH",
                        amount={"amount": 500_000_000_000_000_000, "decimals": 18, "symbol": "ETH"},
                    ),
                )
            return httpx.Response(200, json={"ok": True})

        # human_readable = 0.5 ETH → fits within 1.0 auto limit
        policy = PaymentPolicy(
            max_auto_amount_usd=1.0,
            require_approval_above_usd=1.0,
            max_total_amount_usd=100.0,
        )
        client = X402Client(
            chain_registry=chain_registry,
            wallet_manager=wallet_manager,
            policy=policy,
            price_feed=StablecoinPriceFeed(),
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )
        resp = await client.request("GET", "https://api.example.com/premium")
        assert resp.status_code == 200


class TestPackageExports:
    """Verify X402Client is exported from the x402 package."""

    def test_x402_client_importable(self):
        import blockclaw.x402 as x402_pkg

        assert hasattr(x402_pkg, "X402Client")

    def test_x402_client_in_all(self):
        import blockclaw.x402 as x402_pkg

        assert "X402Client" in x402_pkg.__all__
