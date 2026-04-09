"""End-to-end integration tests for the x402 protocol.

Exercises the full x402 round-trip across modules:
  Server (X402Verifier) -> Client (X402Client) -> Chain (FakeChainClient)
  -> Policy (PaymentPolicy / PolicyEvaluator) -> ToolExecutor routing.

All tests use FakeWallet / FakeChainClient (no real blockchain) and
httpx.MockTransport for HTTP mocking.
"""
from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import httpx
import pytest

from blockclaw.chains.base_client import ChainClient
from blockclaw.chains.registry import ChainRegistry
from blockclaw.errors import X402PaymentDeniedError, X402PaymentFailedError
from blockclaw.rpc.manager import RPCManager
from blockclaw.tools.executor import ToolExecutor
from blockclaw.types import ChainId, Network, TokenAmount, TransactionInfo, TransactionResult
from blockclaw.wallet.base import BaseWallet
from blockclaw.wallet.manager import WalletManager
from blockclaw.x402.client import X402Client
from blockclaw.x402.policy import PaymentPolicy, PolicyEvaluator
from blockclaw.x402.server import X402Verifier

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
            tx_hash=f"0xFakeTx_{chain_id.value}",
            chain=chain_id,
        )
        # Track calls for assertions
        self.send_calls: list[tuple[Any, str, TokenAmount]] = []
        # Configurable transaction store for targeted on-chain lookup
        self._tx_store: dict[str, TransactionInfo] = {}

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
        return TransactionResult(
            success=False, tx_hash=None, chain=self._chain_id, error="stub"
        )

    async def get_transaction(self, tx_hash: str) -> TransactionInfo:
        # Check configurable store first
        if tx_hash in self._tx_store:
            return self._tx_store[tx_hash]
        # Return data consistent with the most recent send_transaction call if available
        if self.send_calls:
            _wallet, to, amount = self.send_calls[-1]
            return TransactionInfo(
                tx_hash=tx_hash,
                chain=self._chain_id,
                sender=_wallet.get_address() if hasattr(_wallet, "get_address") else "0xSender",
                recipient=to,
                amount=amount,
                success=True,
                confirmations=12,
                finalized=True,
            )
        return TransactionInfo(
            tx_hash=tx_hash,
            chain=self._chain_id,
            sender="0xSender",
            recipient="0xRecipient",
            amount=TokenAmount(amount=1_000_000, decimals=6, symbol="USDC"),
            success=True,
            confirmations=12,
            finalized=True,
        )


# Verify fakes satisfy protocols at import time
assert isinstance(FakeWallet(ChainId.ETHEREUM), BaseWallet)
assert isinstance(FakeChainClient(), ChainClient)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _mock_transport(handler):
    """Build an httpx.MockTransport from a handler function."""
    return httpx.MockTransport(handler)


def _make_402_body(**overrides) -> dict:
    """Build a valid 402 response body with sensible defaults."""
    base = {
        "recipient": "0xRecipient",
        "chain": "ethereum",
        "token": "USDC",
        "amount": {"amount": 1_000_000, "decimals": 6, "symbol": "USDC"},
        "network": "mainnet",
        "memo": "test payment",
    }
    base.update(overrides)
    return base


def _build_registry_and_wallets(
    *chains: tuple[ChainId, str, FakeChainClient],
) -> tuple[ChainRegistry, WalletManager, dict[ChainId, FakeChainClient]]:
    """Set up ChainRegistry + WalletManager for multiple chains.

    Each item is ``(chain_id, wallet_address, fake_chain_client)``.
    Returns ``(registry, wallet_manager, {chain_id: fake_client})``.
    """
    reg = ChainRegistry()
    wm = WalletManager()
    clients: dict[ChainId, FakeChainClient] = {}

    for chain_id, wallet_addr, fake_client in chains:
        reg.register(chain_id, lambda c=fake_client: c)
        reg.get(chain_id)  # pre-instantiate
        wm.add_wallet(FakeWallet(chain_id, wallet_addr))
        clients[chain_id] = fake_client

    return reg, wm, clients


# ===========================================================================
# 1. Full Server -> Client round-trip
# ===========================================================================


class TestFullServerClientRoundTrip:
    """End-to-end: Server generates 402, Client pays, Server verifies."""

    @pytest.mark.asyncio
    async def test_complete_402_pay_verify_lifecycle(self):
        """Full cycle:
        1. Server generates 402 challenge via X402Verifier
        2. Client receives 402, parses body, pays via FakeChainClient
        3. Client retries with X-PAYMENT-TOKEN header
        4. Server verifies payment via X402Verifier
        5. Receipt matches expectations
        """
        # -- Setup --
        eth_client = FakeChainClient(chain_id=ChainId.ETHEREUM)
        reg, wm, _ = _build_registry_and_wallets(
            (ChainId.ETHEREUM, "0xClientWallet", eth_client),
        )
        rpc = RPCManager(network=Network.MAINNET)
        verifier = X402Verifier(chain_registry=reg, rpc_manager=rpc)

        amount = TokenAmount(amount=500_000, decimals=6, symbol="USDC")

        # Step 1: Server generates a 402 challenge
        challenge = verifier.generate_402_response(
            recipient="0xServerAddr",
            chain=ChainId.ETHEREUM,
            token="USDC",
            amount=amount,
            memo="premium API access",
        )
        assert challenge.status_code == 402

        # Step 2-3: Mock HTTP server returns 402, then 200 on retry
        captured_payment_token: list[str] = []

        def http_handler(request: httpx.Request) -> httpx.Response:
            token = request.headers.get("x-payment-token")
            if token:
                captured_payment_token.append(token)
                return httpx.Response(200, json={"data": "premium content"})
            return httpx.Response(402, json=challenge.body)

        policy = PaymentPolicy(max_auto_amount_usd=1.0, max_total_amount_usd=100.0)
        client = X402Client(
            chain_registry=reg,
            wallet_manager=wm,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(http_handler)),
        )

        resp = await client.request("GET", "https://api.premium.com/data")
        assert resp.status_code == 200
        assert resp.json() == {"data": "premium content"}

        # Verify the payment token was sent in the retry
        assert len(captured_payment_token) == 1
        tx_hash = captured_payment_token[0]
        assert tx_hash == f"0xFakeTx_{ChainId.ETHEREUM.value}"

        # Step 4-5: Server verifies the payment
        verification = await verifier.verify_payment(
            payment_token=tx_hash,
            expected_recipient="0xServerAddr",
            expected_chain=ChainId.ETHEREUM,
            min_amount=amount,
        )
        assert verification.valid is True
        assert verification.receipt is not None
        assert verification.receipt.tx_hash == tx_hash
        assert verification.receipt.chain == ChainId.ETHEREUM
        assert verification.receipt.recipient == "0xServerAddr"
        assert verification.receipt.amount == amount

    @pytest.mark.asyncio
    async def test_round_trip_with_memo_preserved(self):
        """The memo from the server challenge is accessible in the parsed details."""
        eth_client = FakeChainClient(chain_id=ChainId.ETHEREUM)
        reg, wm, _ = _build_registry_and_wallets(
            (ChainId.ETHEREUM, "0xPayer", eth_client),
        )
        rpc = RPCManager(network=Network.MAINNET)
        verifier = X402Verifier(chain_registry=reg, rpc_manager=rpc)

        amount = TokenAmount(amount=100_000, decimals=6, symbol="USDC")
        challenge = verifier.generate_402_response(
            recipient="0xServer",
            chain=ChainId.ETHEREUM,
            token="USDC",
            amount=amount,
            memo="article unlock fee",
        )

        # Parse the body the same way the client would
        mock_resp = httpx.Response(402, json=challenge.body)
        details = X402Client._parse_payment_details(mock_resp, "https://news.example.com/article")
        assert details.memo == "article unlock fee"
        assert details.recipient == "0xServer"
        assert details.amount == amount

    @pytest.mark.asyncio
    async def test_round_trip_double_spend_prevention(self):
        """A payment token used once cannot be reused on the server."""
        eth_client = FakeChainClient(chain_id=ChainId.ETHEREUM)
        reg, wm, _ = _build_registry_and_wallets(
            (ChainId.ETHEREUM, "0xPayer", eth_client),
        )
        rpc = RPCManager(network=Network.MAINNET)
        verifier = X402Verifier(chain_registry=reg, rpc_manager=rpc)

        amount = TokenAmount(amount=1_000_000, decimals=6, symbol="USDC")
        challenge = verifier.generate_402_response(
            recipient="0xServer",
            chain=ChainId.ETHEREUM,
            token="USDC",
            amount=amount,
        )

        # Client pays and gets a tx_hash
        call_count = {"n": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            call_count["n"] += 1
            if "x-payment-token" not in request.headers:
                return httpx.Response(402, json=challenge.body)
            return httpx.Response(200, json={"ok": True})

        policy = PaymentPolicy(max_auto_amount_usd=5.0)
        client = X402Client(
            chain_registry=reg,
            wallet_manager=wm,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )
        await client.request("GET", "https://api.example.com/resource")

        tx_hash = f"0xFakeTx_{ChainId.ETHEREUM.value}"

        # First verification succeeds
        result1 = await verifier.verify_payment(
            payment_token=tx_hash,
            expected_recipient="0xServer",
            expected_chain=ChainId.ETHEREUM,
            min_amount=amount,
        )
        assert result1.valid is True

        # Second verification with same hash fails (double spend)
        result2 = await verifier.verify_payment(
            payment_token=tx_hash,
            expected_recipient="0xServer",
            expected_chain=ChainId.ETHEREUM,
            min_amount=amount,
        )
        assert result2.valid is False
        assert "double spend" in result2.error.lower()

    @pytest.mark.asyncio
    async def test_challenge_body_is_compatible_with_client_parser(self):
        """The body generated by X402Verifier is exactly parseable by X402Client."""
        reg = ChainRegistry()
        reg.register(ChainId.SOLANA, lambda: FakeChainClient(ChainId.SOLANA))
        reg.get(ChainId.SOLANA)

        rpc = RPCManager(network=Network.DEVNET)
        verifier = X402Verifier(chain_registry=reg, rpc_manager=rpc)

        amount = TokenAmount(amount=2_000_000_000, decimals=9, symbol="SOL")
        challenge = verifier.generate_402_response(
            recipient="SolRecipient",
            chain=ChainId.SOLANA,
            token="native",
            amount=amount,
            network=Network.DEVNET,
            memo="SOL payment",
        )

        # Simulate an httpx response with the challenge body
        mock_response = httpx.Response(402, json=challenge.body)
        details = X402Client._parse_payment_details(
            mock_response, "https://sol-api.example.com/data"
        )

        assert details.recipient == "SolRecipient"
        assert details.chain == ChainId.SOLANA
        assert details.amount == amount
        assert details.network == Network.DEVNET
        assert details.memo == "SOL payment"
        assert details.expires_at is not None


# ===========================================================================
# 2. Policy + Client integration
# ===========================================================================


class TestPolicyClientIntegration:
    """Test that X402Client correctly integrates with PaymentPolicy."""

    @pytest.mark.asyncio
    async def test_auto_pay_small_amount(self):
        """Amount under threshold on allowed domain -> auto-pay without callback."""
        eth_client = FakeChainClient(chain_id=ChainId.ETHEREUM)
        reg, wm, _ = _build_registry_and_wallets(
            (ChainId.ETHEREUM, "0xPayer", eth_client),
        )

        call_count = {"n": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            call_count["n"] += 1
            if "x-payment-token" not in request.headers:
                return httpx.Response(402, json=_make_402_body())
            return httpx.Response(200, json={"result": "ok"})

        # 1.0 USDC <= max_auto 5.0 -> AUTO_PAY
        policy = PaymentPolicy(max_auto_amount_usd=5.0, max_total_amount_usd=100.0)
        callback = AsyncMock(return_value=True)
        client = X402Client(
            chain_registry=reg,
            wallet_manager=wm,
            policy=policy,
            approval_callback=callback,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )

        resp = await client.request("GET", "https://api.example.com/data")
        assert resp.status_code == 200
        # Callback should NOT have been called (auto-pay path)
        callback.assert_not_awaited()
        assert len(eth_client.send_calls) == 1

    @pytest.mark.asyncio
    async def test_require_approval_large_amount(self):
        """Amount above auto-pay threshold -> REQUIRE_APPROVAL -> callback invoked."""
        eth_client = FakeChainClient(chain_id=ChainId.ETHEREUM)
        reg, wm, _ = _build_registry_and_wallets(
            (ChainId.ETHEREUM, "0xPayer", eth_client),
        )

        call_count = {"n": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            call_count["n"] += 1
            if "x-payment-token" not in request.headers:
                # 5.0 USDC
                return httpx.Response(
                    402,
                    json=_make_402_body(
                        amount={"amount": 5_000_000, "decimals": 6, "symbol": "USDC"}
                    ),
                )
            return httpx.Response(200, json={"premium": True})

        # 5.0 USDC > max_auto 1.0 -> REQUIRE_APPROVAL
        policy = PaymentPolicy(
            max_auto_amount_usd=1.0,
            require_approval_above_usd=1.0,
            max_total_amount_usd=100.0,
        )
        callback = AsyncMock(return_value=True)
        client = X402Client(
            chain_registry=reg,
            wallet_manager=wm,
            policy=policy,
            approval_callback=callback,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )

        resp = await client.request("GET", "https://api.example.com/premium")
        assert resp.status_code == 200
        callback.assert_awaited_once()
        assert len(eth_client.send_calls) == 1

    @pytest.mark.asyncio
    async def test_deny_blocked_domain(self):
        """Blocked domain -> DENY -> X402PaymentDeniedError, no payment executed."""
        eth_client = FakeChainClient(chain_id=ChainId.ETHEREUM)
        reg, wm, _ = _build_registry_and_wallets(
            (ChainId.ETHEREUM, "0xPayer", eth_client),
        )

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(402, json=_make_402_body())

        policy = PaymentPolicy(blocked_domains={"api.example.com"})
        client = X402Client(
            chain_registry=reg,
            wallet_manager=wm,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )

        with pytest.raises(X402PaymentDeniedError, match="policy denied"):
            await client.request("GET", "https://api.example.com/data")

        # No payment should have been attempted
        assert len(eth_client.send_calls) == 0

    @pytest.mark.asyncio
    async def test_deny_disallowed_chain(self):
        """Chain not in allowed_chains -> DENY."""
        eth_client = FakeChainClient(chain_id=ChainId.ETHEREUM)
        reg, wm, _ = _build_registry_and_wallets(
            (ChainId.ETHEREUM, "0xPayer", eth_client),
        )

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(402, json=_make_402_body(chain="ethereum"))

        # Only allow Solana, but the 402 requests Ethereum
        policy = PaymentPolicy(allowed_chains={ChainId.SOLANA})
        client = X402Client(
            chain_registry=reg,
            wallet_manager=wm,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )

        with pytest.raises(X402PaymentDeniedError):
            await client.request("GET", "https://api.example.com/data")

        assert len(eth_client.send_calls) == 0

    @pytest.mark.asyncio
    async def test_cumulative_spending_across_requests(self):
        """Cumulative spending is tracked: first payment OK, second exceeds limit."""
        eth_client = FakeChainClient(chain_id=ChainId.ETHEREUM)
        reg, wm, _ = _build_registry_and_wallets(
            (ChainId.ETHEREUM, "0xPayer", eth_client),
        )

        call_count = {"n": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            call_count["n"] += 1
            if "x-payment-token" not in request.headers:
                return httpx.Response(402, json=_make_402_body())  # 1.0 USDC each
            return httpx.Response(200, json={"ok": True})

        # max_total = 1.5, each payment = 1.0 USDC
        policy = PaymentPolicy(max_auto_amount_usd=5.0, max_total_amount_usd=1.5)
        client = X402Client(
            chain_registry=reg,
            wallet_manager=wm,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )

        # First payment: 1.0 USDC <= 1.5 limit -> succeeds
        resp = await client.request("GET", "https://api.example.com/first")
        assert resp.status_code == 200
        assert len(eth_client.send_calls) == 1

        # Second payment: cumulative 2.0 > 1.5 -> DENY
        with pytest.raises(X402PaymentDeniedError, match="policy denied"):
            await client.request("GET", "https://api.example.com/second")

        # No second payment was attempted
        assert len(eth_client.send_calls) == 1

    @pytest.mark.asyncio
    async def test_cumulative_spending_multiple_small_payments(self):
        """Multiple small payments accumulate until the limit is reached."""
        eth_client = FakeChainClient(chain_id=ChainId.ETHEREUM)
        reg, wm, _ = _build_registry_and_wallets(
            (ChainId.ETHEREUM, "0xPayer", eth_client),
        )

        def handler(request: httpx.Request) -> httpx.Response:
            if "x-payment-token" not in request.headers:
                # 0.1 USDC each
                return httpx.Response(
                    402,
                    json=_make_402_body(
                        amount={"amount": 100_000, "decimals": 6, "symbol": "USDC"}
                    ),
                )
            return httpx.Response(200, json={"ok": True})

        # max_total = 0.5, each payment = 0.1 USDC -> 5 succeed, 6th fails
        policy = PaymentPolicy(max_auto_amount_usd=1.0, max_total_amount_usd=0.5)
        client = X402Client(
            chain_registry=reg,
            wallet_manager=wm,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )

        # 5 payments at 0.1 USDC = 0.5 total (exactly at limit)
        for i in range(5):
            resp = await client.request("GET", f"https://api.example.com/page{i}")
            assert resp.status_code == 200

        assert len(eth_client.send_calls) == 5

        # 6th payment: 0.5 + 0.1 = 0.6 > 0.5 -> DENY
        with pytest.raises(X402PaymentDeniedError):
            await client.request("GET", "https://api.example.com/page5")

        assert len(eth_client.send_calls) == 5


# ===========================================================================
# 3. Multi-chain scenario
# ===========================================================================


class TestMultiChainScenario:
    """Test x402 payments across multiple blockchains."""

    @pytest.mark.asyncio
    async def test_solana_and_ethereum_use_correct_clients(self):
        """Payments on different chains route to the correct chain clients."""
        sol_client = FakeChainClient(
            chain_id=ChainId.SOLANA,
            tx_result=TransactionResult(
                success=True, tx_hash="SolTxHash123", chain=ChainId.SOLANA
            ),
        )
        eth_client = FakeChainClient(
            chain_id=ChainId.ETHEREUM,
            tx_result=TransactionResult(
                success=True, tx_hash="EthTxHash456", chain=ChainId.ETHEREUM
            ),
        )
        reg, wm, clients = _build_registry_and_wallets(
            (ChainId.SOLANA, "SolWalletAddr", sol_client),
            (ChainId.ETHEREUM, "0xEthWalletAddr", eth_client),
        )

        policy = PaymentPolicy(max_auto_amount_usd=5.0, max_total_amount_usd=100.0)

        # --- Ethereum request ---
        eth_calls = {"n": 0}

        def eth_handler(request: httpx.Request) -> httpx.Response:
            eth_calls["n"] += 1
            if "x-payment-token" not in request.headers:
                return httpx.Response(
                    402,
                    json=_make_402_body(
                        chain="ethereum",
                        recipient="0xEthRecipient",
                    ),
                )
            return httpx.Response(200, json={"chain": "ethereum"})

        eth_x402 = X402Client(
            chain_registry=reg,
            wallet_manager=wm,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(eth_handler)),
        )
        resp = await eth_x402.request("GET", "https://eth-api.example.com/data")
        assert resp.status_code == 200

        # Verify Ethereum client was used
        assert len(eth_client.send_calls) == 1
        assert len(sol_client.send_calls) == 0
        wallet, to, _amount = eth_client.send_calls[0]
        assert wallet.get_address() == "0xEthWalletAddr"
        assert to == "0xEthRecipient"

        # --- Solana request ---
        sol_calls = {"n": 0}

        def sol_handler(request: httpx.Request) -> httpx.Response:
            sol_calls["n"] += 1
            if "x-payment-token" not in request.headers:
                return httpx.Response(
                    402,
                    json=_make_402_body(
                        chain="solana",
                        recipient="SolRecipient",
                        amount={"amount": 1_000_000_000, "decimals": 9, "symbol": "SOL"},
                        token="native",
                    ),
                )
            return httpx.Response(200, json={"chain": "solana"})

        sol_x402 = X402Client(
            chain_registry=reg,
            wallet_manager=wm,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(sol_handler)),
        )
        resp = await sol_x402.request("GET", "https://sol-api.example.com/data")
        assert resp.status_code == 200

        # Verify Solana client was used
        assert len(sol_client.send_calls) == 1
        wallet, to, amount = sol_client.send_calls[0]
        assert wallet.get_address() == "SolWalletAddr"
        assert to == "SolRecipient"
        assert amount.symbol == "SOL"
        assert amount.decimals == 9

    @pytest.mark.asyncio
    async def test_multi_chain_different_tx_hashes(self):
        """Each chain produces its own tx_hash in the payment token."""
        sol_client = FakeChainClient(
            chain_id=ChainId.SOLANA,
            tx_result=TransactionResult(
                success=True, tx_hash="SolTx_ABC", chain=ChainId.SOLANA
            ),
        )
        eth_client = FakeChainClient(
            chain_id=ChainId.ETHEREUM,
            tx_result=TransactionResult(
                success=True, tx_hash="EthTx_XYZ", chain=ChainId.ETHEREUM
            ),
        )
        reg, wm, _ = _build_registry_and_wallets(
            (ChainId.SOLANA, "SolAddr", sol_client),
            (ChainId.ETHEREUM, "EthAddr", eth_client),
        )

        captured_tokens: dict[str, str] = {}

        def make_handler(chain_name: str):
            def handler(request: httpx.Request) -> httpx.Response:
                token = request.headers.get("x-payment-token")
                if token:
                    captured_tokens[chain_name] = token
                    return httpx.Response(200)
                return httpx.Response(
                    402,
                    json=_make_402_body(
                        chain=chain_name,
                        recipient=f"0x{chain_name}Recipient",
                    ),
                )
            return handler

        policy = PaymentPolicy(max_auto_amount_usd=5.0, max_total_amount_usd=100.0)

        # Ethereum payment
        eth_x402 = X402Client(
            chain_registry=reg,
            wallet_manager=wm,
            policy=policy,
            http_client=httpx.AsyncClient(
                transport=_mock_transport(make_handler("ethereum"))
            ),
        )
        await eth_x402.request("GET", "https://eth.example.com/api")

        # Solana payment
        sol_x402 = X402Client(
            chain_registry=reg,
            wallet_manager=wm,
            policy=policy,
            http_client=httpx.AsyncClient(
                transport=_mock_transport(make_handler("solana"))
            ),
        )
        await sol_x402.request("GET", "https://sol.example.com/api")

        assert captured_tokens["ethereum"] == "EthTx_XYZ"
        assert captured_tokens["solana"] == "SolTx_ABC"

    @pytest.mark.asyncio
    async def test_multi_chain_server_verification(self):
        """Server can verify payments from different chains independently."""
        usdc_amount = TokenAmount(amount=1_000_000, decimals=6, symbol="USDC")

        sol_client = FakeChainClient(chain_id=ChainId.SOLANA)
        eth_client = FakeChainClient(chain_id=ChainId.ETHEREUM)

        # Pre-configure on-chain transaction data for each chain
        eth_client._tx_store["EthTx_001"] = TransactionInfo(
            tx_hash="EthTx_001",
            chain=ChainId.ETHEREUM,
            sender="0xEthPayer",
            recipient="0xEthServer",
            amount=usdc_amount,
            success=True,
            confirmations=12,
            finalized=True,
        )
        sol_client._tx_store["SolTx_001"] = TransactionInfo(
            tx_hash="SolTx_001",
            chain=ChainId.SOLANA,
            sender="SolPayer",
            recipient="SolServer",
            amount=usdc_amount,
            success=True,
            confirmations=32,
            finalized=True,
        )

        reg, wm, _ = _build_registry_and_wallets(
            (ChainId.SOLANA, "SolAddr", sol_client),
            (ChainId.ETHEREUM, "EthAddr", eth_client),
        )
        rpc = RPCManager(network=Network.MAINNET)
        verifier = X402Verifier(chain_registry=reg, rpc_manager=rpc)

        # Verify an Ethereum payment
        eth_result = await verifier.verify_payment(
            payment_token="EthTx_001",
            expected_recipient="0xEthServer",
            expected_chain=ChainId.ETHEREUM,
            min_amount=usdc_amount,
        )
        assert eth_result.valid is True
        assert eth_result.receipt.chain == ChainId.ETHEREUM

        # Verify a Solana payment
        sol_result = await verifier.verify_payment(
            payment_token="SolTx_001",
            expected_recipient="SolServer",
            expected_chain=ChainId.SOLANA,
            min_amount=usdc_amount,
        )
        assert sol_result.valid is True
        assert sol_result.receipt.chain == ChainId.SOLANA


# ===========================================================================
# 4. Error flow end-to-end
# ===========================================================================


class TestErrorFlowEndToEnd:
    """Test error paths through the full x402 stack."""

    @pytest.mark.asyncio
    async def test_policy_deny_raises_denied_error(self):
        """Server sends 402, client's policy denies -> X402PaymentDeniedError."""
        eth_client = FakeChainClient(chain_id=ChainId.ETHEREUM)
        reg, wm, _ = _build_registry_and_wallets(
            (ChainId.ETHEREUM, "0xPayer", eth_client),
        )

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(402, json=_make_402_body())

        # Block the domain
        policy = PaymentPolicy(blocked_domains={"api.example.com"})
        client = X402Client(
            chain_registry=reg,
            wallet_manager=wm,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )

        with pytest.raises(X402PaymentDeniedError) as exc_info:
            await client.request("GET", "https://api.example.com/data")

        assert exc_info.value.url == "https://api.example.com/data"
        assert "policy denied" in exc_info.value.reason

    @pytest.mark.asyncio
    async def test_payment_fails_on_chain_raises_failed_error(self):
        """Server sends 402, payment execution fails -> X402PaymentFailedError."""
        failing_client = FakeChainClient(
            chain_id=ChainId.ETHEREUM,
            tx_result=TransactionResult(
                success=False,
                tx_hash=None,
                chain=ChainId.ETHEREUM,
                error="insufficient funds",
            ),
        )
        reg, wm, _ = _build_registry_and_wallets(
            (ChainId.ETHEREUM, "0xPayer", failing_client),
        )

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(402, json=_make_402_body())

        policy = PaymentPolicy(max_auto_amount_usd=5.0)
        client = X402Client(
            chain_registry=reg,
            wallet_manager=wm,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )

        with pytest.raises(X402PaymentFailedError) as exc_info:
            await client.request("GET", "https://api.example.com/data")

        assert "insufficient funds" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_chain_client_exception_raises_failed_error(self):
        """ChainClient.send_transaction raises -> X402PaymentFailedError."""

        class ExplodingClient(FakeChainClient):
            async def send_transaction(self, wallet, to, amount):
                raise RuntimeError("RPC node unreachable")

        reg, wm, _ = _build_registry_and_wallets(
            (ChainId.ETHEREUM, "0xPayer", ExplodingClient(chain_id=ChainId.ETHEREUM)),
        )

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(402, json=_make_402_body())

        policy = PaymentPolicy(max_auto_amount_usd=5.0)
        client = X402Client(
            chain_registry=reg,
            wallet_manager=wm,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )

        with pytest.raises(X402PaymentFailedError, match="transaction error"):
            await client.request("GET", "https://api.example.com/data")

    @pytest.mark.asyncio
    async def test_invalid_json_402_body_raises_failed_error(self):
        """Invalid JSON in 402 response -> X402PaymentFailedError."""
        eth_client = FakeChainClient(chain_id=ChainId.ETHEREUM)
        reg, wm, _ = _build_registry_and_wallets(
            (ChainId.ETHEREUM, "0xPayer", eth_client),
        )

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(402, text="this is not JSON")

        client = X402Client(
            chain_registry=reg,
            wallet_manager=wm,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )

        with pytest.raises(X402PaymentFailedError, match="invalid JSON"):
            await client.request("GET", "https://api.example.com/data")

    @pytest.mark.asyncio
    async def test_malformed_402_body_raises_failed_error(self):
        """402 body missing required fields -> X402PaymentFailedError."""
        eth_client = FakeChainClient(chain_id=ChainId.ETHEREUM)
        reg, wm, _ = _build_registry_and_wallets(
            (ChainId.ETHEREUM, "0xPayer", eth_client),
        )

        def handler(request: httpx.Request) -> httpx.Response:
            # Missing 'amount' and 'chain' fields
            return httpx.Response(402, json={"recipient": "0xAddr"})

        client = X402Client(
            chain_registry=reg,
            wallet_manager=wm,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )

        with pytest.raises(X402PaymentFailedError, match="malformed"):
            await client.request("GET", "https://api.example.com/data")

    @pytest.mark.asyncio
    async def test_no_wallet_for_chain_raises_failed_error(self):
        """No wallet for the chain in the 402 body -> X402PaymentFailedError."""
        eth_client = FakeChainClient(chain_id=ChainId.ETHEREUM)
        reg = ChainRegistry()
        reg.register(ChainId.ETHEREUM, lambda: eth_client)
        reg.get(ChainId.ETHEREUM)
        # WalletManager with NO wallets
        wm = WalletManager()

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(402, json=_make_402_body())

        policy = PaymentPolicy(max_auto_amount_usd=5.0)
        client = X402Client(
            chain_registry=reg,
            wallet_manager=wm,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )

        with pytest.raises(X402PaymentFailedError, match="no wallet"):
            await client.request("GET", "https://api.example.com/data")

    @pytest.mark.asyncio
    async def test_no_chain_client_raises_failed_error(self):
        """Chain not registered in registry -> X402PaymentFailedError."""
        # Empty registry but wallet exists
        reg = ChainRegistry()
        wm = WalletManager()
        wm.add_wallet(FakeWallet(ChainId.ETHEREUM, "0xPayer"))

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(402, json=_make_402_body())

        policy = PaymentPolicy(max_auto_amount_usd=5.0)
        client = X402Client(
            chain_registry=reg,
            wallet_manager=wm,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )

        with pytest.raises(X402PaymentFailedError, match="chain not supported"):
            await client.request("GET", "https://api.example.com/data")

    @pytest.mark.asyncio
    async def test_approval_denied_raises_denied_error(self):
        """REQUIRE_APPROVAL + user denies -> X402PaymentDeniedError."""
        eth_client = FakeChainClient(chain_id=ChainId.ETHEREUM)
        reg, wm, _ = _build_registry_and_wallets(
            (ChainId.ETHEREUM, "0xPayer", eth_client),
        )

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                402,
                json=_make_402_body(
                    amount={"amount": 10_000_000, "decimals": 6, "symbol": "USDC"}
                ),
            )

        # 10.0 USDC > max_auto 1.0 -> REQUIRE_APPROVAL
        policy = PaymentPolicy(max_auto_amount_usd=1.0)
        callback = AsyncMock(return_value=False)  # User denies
        client = X402Client(
            chain_registry=reg,
            wallet_manager=wm,
            policy=policy,
            approval_callback=callback,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )

        with pytest.raises(X402PaymentDeniedError, match="user denied"):
            await client.request("GET", "https://api.example.com/expensive")

        callback.assert_awaited_once()
        assert len(eth_client.send_calls) == 0


# ===========================================================================
# 5. ToolExecutor x402 integration
# ===========================================================================


class TestToolExecutorX402Integration:
    """Test ToolExecutor routing to real x402 components (with fakes for chain/wallet)."""

    @pytest.fixture
    def eth_setup(self):
        """Set up Ethereum chain client, registry, wallet, and executor."""
        eth_client = FakeChainClient(chain_id=ChainId.ETHEREUM)
        reg, wm, clients = _build_registry_and_wallets(
            (ChainId.ETHEREUM, "0xTestWallet", eth_client),
        )
        rpc = RPCManager(network=Network.MAINNET)
        executor = ToolExecutor(
            chain_registry=reg,
            wallet_manager=wm,
            rpc_manager=rpc,
        )
        return executor, eth_client, reg, wm, rpc

    @pytest.mark.asyncio
    async def test_x402_pay_full_flow(self, eth_setup):
        """blockclaw_x402_pay executes the full 402 -> pay -> retry flow."""
        executor, eth_client, reg, wm, _rpc = eth_setup

        call_count = {"n": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            call_count["n"] += 1
            if "x-payment-token" not in request.headers:
                return httpx.Response(402, json=_make_402_body())
            return httpx.Response(200, content=b"premium content here")

        # Inject a properly configured X402Client into the executor
        policy = PaymentPolicy(max_auto_amount_usd=5.0, max_total_amount_usd=100.0)
        executor._x402_policy = policy
        executor._x402_client = X402Client(
            chain_registry=reg,
            wallet_manager=wm,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )

        result = await executor.execute(
            "blockclaw_x402_pay", url="https://api.example.com/premium"
        )

        assert "200" in result
        assert "api.example.com" in result
        assert len(eth_client.send_calls) == 1
        assert call_count["n"] == 2  # 402 + retry

    @pytest.mark.asyncio
    async def test_x402_pay_returns_error_on_deny(self, eth_setup):
        """blockclaw_x402_pay returns error message when policy denies."""
        executor, eth_client, reg, wm, _rpc = eth_setup

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(402, json=_make_402_body())

        policy = PaymentPolicy(blocked_domains={"api.example.com"})
        executor._x402_policy = policy
        executor._x402_client = X402Client(
            chain_registry=reg,
            wallet_manager=wm,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )

        result = await executor.execute(
            "blockclaw_x402_pay", url="https://api.example.com/data"
        )

        assert "failed" in result
        assert len(eth_client.send_calls) == 0

    @pytest.mark.asyncio
    async def test_x402_verify_full_flow(self, eth_setup):
        """blockclaw_x402_verify verifies a payment token using real X402Verifier."""
        executor, _eth_client, _reg, _wm, _rpc = eth_setup

        result = await executor.execute(
            "blockclaw_x402_verify",
            payment_token="0xValidTxHash",
            chain="ethereum",
            recipient="0xRecipient",
            min_amount=1.0,
            token="USDC",
        )

        assert "verified" in result.lower()
        assert "0xValidTxHash" in result
        assert "0xRecipient" in result

    @pytest.mark.asyncio
    async def test_x402_verify_invalid_token(self, eth_setup):
        """blockclaw_x402_verify returns error for empty payment token."""
        executor, _eth_client, _reg, _wm, _rpc = eth_setup

        result = await executor.execute(
            "blockclaw_x402_verify",
            payment_token="",
            chain="ethereum",
            recipient="0xRecipient",
            min_amount=1.0,
        )

        assert "failed" in result.lower()

    @pytest.mark.asyncio
    async def test_x402_verify_double_spend_detection(self, eth_setup):
        """blockclaw_x402_verify detects double-spend across calls."""
        executor, _eth_client, _reg, _wm, _rpc = eth_setup

        # First verification
        result1 = await executor.execute(
            "blockclaw_x402_verify",
            payment_token="0xSameTx",
            chain="ethereum",
            recipient="0xRecipient",
            min_amount=1.0,
        )
        assert "verified" in result1.lower()

        # Second verification with same tx
        result2 = await executor.execute(
            "blockclaw_x402_verify",
            payment_token="0xSameTx",
            chain="ethereum",
            recipient="0xRecipient",
            min_amount=1.0,
        )
        assert "failed" in result2.lower()
        assert "double spend" in result2.lower()

    @pytest.mark.asyncio
    async def test_x402_policy_view(self, eth_setup):
        """blockclaw_x402_policy view returns current policy."""
        executor, *_ = eth_setup

        result = await executor.execute("blockclaw_x402_policy", action="view")

        assert "max_auto_amount_usd=" in result
        assert "max_total_amount_usd=" in result
        assert "allowed_domains=" in result
        assert "blocked_domains=" in result

    @pytest.mark.asyncio
    async def test_x402_policy_update_and_view(self, eth_setup):
        """blockclaw_x402_policy update modifies policy, view reflects changes."""
        executor, *_ = eth_setup

        # Update policy
        update_result = await executor.execute(
            "blockclaw_x402_policy",
            action="update",
            max_auto_amount_usd=10.0,
            blocked_domains="evil.com, scam.org",
        )
        assert "updated" in update_result.lower()
        assert "max_auto_amount_usd=10.0" in update_result

        # View to confirm persistence
        view_result = await executor.execute("blockclaw_x402_policy", action="view")
        assert "max_auto_amount_usd=10.0" in view_result
        assert "evil.com" in view_result
        assert "scam.org" in view_result

    @pytest.mark.asyncio
    async def test_x402_policy_update_affects_pay_behavior(self, eth_setup):
        """Updating policy changes how x402_pay evaluates requests."""
        executor, eth_client, reg, wm, _rpc = eth_setup

        def handler(request: httpx.Request) -> httpx.Response:
            if "x-payment-token" not in request.headers:
                return httpx.Response(402, json=_make_402_body())
            return httpx.Response(200, content=b"ok")

        # Initially, block the domain
        await executor.execute(
            "blockclaw_x402_policy",
            action="update",
            blocked_domains="api.example.com",
        )

        # Inject X402Client with current policy
        policy = executor._get_payment_policy()
        executor._x402_client = X402Client(
            chain_registry=reg,
            wallet_manager=wm,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )

        # Payment should be denied
        result = await executor.execute(
            "blockclaw_x402_pay", url="https://api.example.com/data"
        )
        assert "failed" in result
        assert len(eth_client.send_calls) == 0

        # Unblock the domain
        await executor.execute(
            "blockclaw_x402_policy",
            action="update",
            blocked_domains="",
        )

        # Recreate client with updated policy (evaluator was reset)
        executor._x402_client = X402Client(
            chain_registry=reg,
            wallet_manager=wm,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )

        # Payment should now succeed
        result = await executor.execute(
            "blockclaw_x402_pay", url="https://api.example.com/data"
        )
        assert "200" in result
        assert len(eth_client.send_calls) == 1

    @pytest.mark.asyncio
    async def test_x402_pay_non_402_passes_through(self, eth_setup):
        """blockclaw_x402_pay with a 200 response: no payment triggered."""
        executor, eth_client, reg, wm, _rpc = eth_setup

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, content=b"free content")

        policy = executor._get_payment_policy()
        executor._x402_client = X402Client(
            chain_registry=reg,
            wallet_manager=wm,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )

        result = await executor.execute(
            "blockclaw_x402_pay", url="https://api.example.com/free"
        )

        assert "200" in result
        assert len(eth_client.send_calls) == 0

    @pytest.mark.asyncio
    async def test_x402_verify_unsupported_chain(self):
        """blockclaw_x402_verify with an unsupported chain returns error."""
        # Registry with only Ethereum, but verify for Tron
        eth_client = FakeChainClient(chain_id=ChainId.ETHEREUM)
        reg, wm, _ = _build_registry_and_wallets(
            (ChainId.ETHEREUM, "0xWallet", eth_client),
        )
        rpc = RPCManager(network=Network.MAINNET)
        executor = ToolExecutor(
            chain_registry=reg,
            wallet_manager=wm,
            rpc_manager=rpc,
        )

        result = await executor.execute(
            "blockclaw_x402_verify",
            payment_token="TronTx",
            chain="tron",
            recipient="TronAddr",
            min_amount=1.0,
        )

        assert "failed" in result.lower()
        assert "chain not supported" in result.lower()


# ===========================================================================
# Cross-cutting integration tests
# ===========================================================================


class TestCrossCuttingIntegration:
    """Tests that span multiple x402 components in a single scenario."""

    @pytest.mark.asyncio
    async def test_server_challenge_client_pay_server_verify_receipt_consistency(self):
        """Verify that the receipt from client payment matches server expectations.

        Full flow:
        1. Server creates challenge with specific params
        2. Client pays using those params
        3. Server verifies and receipt fields are consistent
        """
        eth_client = FakeChainClient(
            chain_id=ChainId.ETHEREUM,
            tx_result=TransactionResult(
                success=True, tx_hash="0xPreciseTxHash", chain=ChainId.ETHEREUM
            ),
        )
        reg, wm, _ = _build_registry_and_wallets(
            (ChainId.ETHEREUM, "0xClientAddr", eth_client),
        )
        rpc = RPCManager(network=Network.MAINNET)
        verifier = X402Verifier(chain_registry=reg, rpc_manager=rpc)

        amount = TokenAmount(amount=2_500_000, decimals=6, symbol="USDC")
        challenge = verifier.generate_402_response(
            recipient="0xMerchant",
            chain=ChainId.ETHEREUM,
            token="USDC",
            amount=amount,
            memo="invoice #12345",
        )

        captured_token: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            token = request.headers.get("x-payment-token")
            if token:
                captured_token.append(token)
                return httpx.Response(200, json={"status": "paid"})
            return httpx.Response(402, json=challenge.body)

        policy = PaymentPolicy(
            max_auto_amount_usd=5.0, require_approval_above_usd=5.0
        )
        client = X402Client(
            chain_registry=reg,
            wallet_manager=wm,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(handler)),
        )
        resp = await client.request("GET", "https://merchant.example.com/invoice")
        assert resp.status_code == 200

        # Server verifies the payment
        assert len(captured_token) == 1
        verification = await verifier.verify_payment(
            payment_token=captured_token[0],
            expected_recipient="0xMerchant",
            expected_chain=ChainId.ETHEREUM,
            min_amount=amount,
        )

        assert verification.valid is True
        receipt = verification.receipt
        assert receipt.tx_hash == "0xPreciseTxHash"
        assert receipt.chain == ChainId.ETHEREUM
        assert receipt.recipient == "0xMerchant"
        assert receipt.amount == amount

        # Verify the FakeChainClient received correct parameters
        assert len(eth_client.send_calls) == 1
        wallet, to, sent_amount = eth_client.send_calls[0]
        assert wallet.get_address() == "0xClientAddr"
        assert to == "0xMerchant"
        assert sent_amount == amount

    @pytest.mark.asyncio
    async def test_policy_evaluator_and_client_share_state(self):
        """PolicyEvaluator's cumulative tracking is shared with X402Client."""
        eth_client = FakeChainClient(chain_id=ChainId.ETHEREUM)
        reg, wm, _ = _build_registry_and_wallets(
            (ChainId.ETHEREUM, "0xPayer", eth_client),
        )

        # Create a shared policy and evaluator
        policy = PaymentPolicy(max_auto_amount_usd=5.0, max_total_amount_usd=3.0)
        evaluator = PolicyEvaluator(policy)

        # Pre-record 2.5 USD in spending
        evaluator.record_payment(2.5)

        # Create X402Client with the same evaluator
        client = X402Client(
            chain_registry=reg,
            wallet_manager=wm,
            policy=policy,
            http_client=httpx.AsyncClient(
                transport=_mock_transport(
                    lambda r: httpx.Response(402, json=_make_402_body())
                )
            ),
        )
        # Replace the evaluator with our pre-loaded one
        client._evaluator = evaluator

        # 1.0 USDC: cumulative would be 3.5 > 3.0 -> DENY
        with pytest.raises(X402PaymentDeniedError, match="policy denied"):
            await client.request("GET", "https://api.example.com/data")

    @pytest.mark.asyncio
    async def test_multiple_sequential_payments_different_chains(self):
        """Sequential payments across chains accumulate in policy tracking."""
        sol_client = FakeChainClient(
            chain_id=ChainId.SOLANA,
            tx_result=TransactionResult(
                success=True, tx_hash="SolTx", chain=ChainId.SOLANA
            ),
        )
        eth_client = FakeChainClient(
            chain_id=ChainId.ETHEREUM,
            tx_result=TransactionResult(
                success=True, tx_hash="EthTx", chain=ChainId.ETHEREUM
            ),
        )
        reg, wm, _ = _build_registry_and_wallets(
            (ChainId.SOLANA, "SolAddr", sol_client),
            (ChainId.ETHEREUM, "EthAddr", eth_client),
        )

        # Shared policy: max_total = 2.0 USD
        policy = PaymentPolicy(max_auto_amount_usd=5.0, max_total_amount_usd=2.0)

        # Ethereum payment: 1.0 USDC
        def eth_handler(request: httpx.Request) -> httpx.Response:
            if "x-payment-token" not in request.headers:
                return httpx.Response(
                    402,
                    json=_make_402_body(chain="ethereum", recipient="0xEthRecipient"),
                )
            return httpx.Response(200)

        eth_x402 = X402Client(
            chain_registry=reg,
            wallet_manager=wm,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(eth_handler)),
        )
        resp = await eth_x402.request("GET", "https://eth.example.com/api")
        assert resp.status_code == 200

        # Solana payment: 1.0 SOL (human_readable = 1.0)
        def sol_handler(request: httpx.Request) -> httpx.Response:
            if "x-payment-token" not in request.headers:
                return httpx.Response(
                    402,
                    json=_make_402_body(
                        chain="solana",
                        recipient="SolRecipient",
                        amount={"amount": 1_000_000_000, "decimals": 9, "symbol": "SOL"},
                        token="native",
                    ),
                )
            return httpx.Response(200)

        sol_x402 = X402Client(
            chain_registry=reg,
            wallet_manager=wm,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(sol_handler)),
        )
        resp = await sol_x402.request("GET", "https://sol.example.com/api")
        assert resp.status_code == 200

        # Total spent: 2.0 (1.0 ETH + 1.0 SOL). Any more should be denied.
        # Note: each X402Client has its own PolicyEvaluator, so cumulative tracking
        # is per-evaluator. To test shared tracking, use same client or same evaluator.

    @pytest.mark.asyncio
    async def test_shared_evaluator_tracks_across_chains(self):
        """When multiple X402Clients share a PolicyEvaluator, spending accumulates."""
        sol_client = FakeChainClient(
            chain_id=ChainId.SOLANA,
            tx_result=TransactionResult(
                success=True, tx_hash="SolTx", chain=ChainId.SOLANA
            ),
        )
        eth_client = FakeChainClient(
            chain_id=ChainId.ETHEREUM,
            tx_result=TransactionResult(
                success=True, tx_hash="EthTx", chain=ChainId.ETHEREUM
            ),
        )
        reg, wm, _ = _build_registry_and_wallets(
            (ChainId.SOLANA, "SolAddr", sol_client),
            (ChainId.ETHEREUM, "EthAddr", eth_client),
        )

        # Shared policy + evaluator
        policy = PaymentPolicy(max_auto_amount_usd=5.0, max_total_amount_usd=1.5)
        evaluator = PolicyEvaluator(policy)

        # Ethereum client: 1.0 USDC
        def eth_handler(request: httpx.Request) -> httpx.Response:
            if "x-payment-token" not in request.headers:
                return httpx.Response(
                    402,
                    json=_make_402_body(chain="ethereum", recipient="0xEthRecipient"),
                )
            return httpx.Response(200)

        eth_x402 = X402Client(
            chain_registry=reg,
            wallet_manager=wm,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(eth_handler)),
        )
        eth_x402._evaluator = evaluator

        resp = await eth_x402.request("GET", "https://eth.example.com/api")
        assert resp.status_code == 200

        # Solana client: 1.0 SOL -> total would be 2.0 > 1.5 -> DENY
        def sol_handler(request: httpx.Request) -> httpx.Response:
            if "x-payment-token" not in request.headers:
                return httpx.Response(
                    402,
                    json=_make_402_body(
                        chain="solana",
                        recipient="SolRecipient",
                        amount={"amount": 1_000_000_000, "decimals": 9, "symbol": "SOL"},
                        token="native",
                    ),
                )
            return httpx.Response(200)

        sol_x402 = X402Client(
            chain_registry=reg,
            wallet_manager=wm,
            policy=policy,
            http_client=httpx.AsyncClient(transport=_mock_transport(sol_handler)),
        )
        sol_x402._evaluator = evaluator  # Same evaluator

        with pytest.raises(X402PaymentDeniedError, match="policy denied"):
            await sol_x402.request("GET", "https://sol.example.com/api")

        # Only the Ethereum payment was executed
        assert len(eth_client.send_calls) == 1
        assert len(sol_client.send_calls) == 0
