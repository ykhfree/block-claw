"""Agent-to-agent x402 transaction simulation tests.

Simulates two AI agents — Buyer and Seller — interacting via the x402
protocol over Solana (using FakeWallet and FakeChainClient).

Scenarios:
1. Happy path: Buyer pays Seller, receives resource, payment verified on-chain
2. Policy DENY: Buyer's policy rejects the payment before any chain call
3. Payment Failed: On-chain payment fails, no resource delivered
4. Double Spend: Same tx_hash is rejected on second verification
5. Require Approval: Buyer's policy demands approval callback
6. Expired Challenge: Seller's challenge has expired, Buyer rejects
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any
from unittest.mock import AsyncMock

import httpx
import pytest

from blockclaw.chains.base_client import ChainClient
from blockclaw.chains.registry import ChainRegistry
from blockclaw.errors import X402PaymentDeniedError, X402PaymentFailedError
from blockclaw.rpc.manager import RPCManager
from blockclaw.types import ChainId, Network, TokenAmount, TransactionInfo, TransactionResult
from blockclaw.wallet.base import BaseWallet
from blockclaw.wallet.manager import WalletManager
from blockclaw.x402.client import X402Client
from blockclaw.x402.policy import PaymentPolicy
from blockclaw.x402.server import X402Verifier
from blockclaw.x402.types import VerificationResult, X402PaymentDetails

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
        chain_id: ChainId = ChainId.SOLANA,
        *,
        tx_result: TransactionResult | None = None,
    ) -> None:
        self._chain_id = chain_id
        self._tx_result = tx_result or TransactionResult(
            success=True,
            tx_hash=f"SolFakeTx_{chain_id.value}",
            chain=chain_id,
        )
        self.send_calls: list[tuple[Any, str, TokenAmount]] = []
        self._tx_store: dict[str, TransactionInfo] = {}

    @property
    def chain_id(self) -> ChainId:
        return self._chain_id

    async def get_balance(self, address: str, token: str = "native") -> TokenAmount:
        return TokenAmount(amount=0, decimals=9, symbol="SOL")

    async def get_token_balance(self, address: str, token_mint: str) -> TokenAmount:
        return TokenAmount(amount=0, decimals=6, symbol="USDC")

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
        if tx_hash in self._tx_store:
            return self._tx_store[tx_hash]
        # Return data consistent with the most recent send_transaction call
        if self.send_calls:
            _wallet, to, amount = self.send_calls[-1]
            return TransactionInfo(
                tx_hash=tx_hash,
                chain=self._chain_id,
                sender=_wallet.get_address() if hasattr(_wallet, "get_address") else "0xSender",
                recipient=to,
                amount=amount,
                success=True,
                confirmations=32,
                finalized=True,
            )
        return TransactionInfo(
            tx_hash=tx_hash,
            chain=self._chain_id,
            sender="0xSender",
            recipient="0xRecipient",
            amount=TokenAmount(amount=1_000_000, decimals=6, symbol="USDC"),
            success=True,
            confirmations=32,
            finalized=True,
        )


# Verify fakes satisfy protocols at import time
assert isinstance(FakeWallet(ChainId.SOLANA), BaseWallet)
assert isinstance(FakeChainClient(), ChainClient)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

SELLER_ADDRESS = "SellerSolAddr1111111111111111111111111111111"
BUYER_ADDRESS = "BuyerSolAddr2222222222222222222222222222222"
PAYMENT_AMOUNT = TokenAmount(amount=1_000_000, decimals=6, symbol="USDC")
TX_HASH = "SolFakeTx_simulation_001"
RESOURCE_URL = "https://seller.example.com/api/data"
RESOURCE_PAYLOAD = {"data": "premium agent intelligence", "status": "ok"}

# ---------------------------------------------------------------------------
# SellerAgent — wraps X402Verifier with an HTTP handler for MockTransport
# ---------------------------------------------------------------------------


class SellerAgent:
    """Simulates a seller agent that gates resources behind x402 payments.

    Provides a sync HTTP handler (for httpx.MockTransport) and an async
    verification method (for test assertions).
    """

    def __init__(
        self,
        verifier: X402Verifier,
        *,
        recipient: str = SELLER_ADDRESS,
        chain: ChainId = ChainId.SOLANA,
        token: str = "USDC",
        amount: TokenAmount = PAYMENT_AMOUNT,
        resource_payload: dict | None = None,
        expires_in_seconds: int = 300,
    ) -> None:
        self.verifier = verifier
        self.recipient = recipient
        self.chain = chain
        self.token = token
        self.amount = amount
        self.resource_payload = resource_payload or RESOURCE_PAYLOAD
        self.expires_in_seconds = expires_in_seconds
        self.received_tokens: list[str] = []

    def http_handler(self, request: httpx.Request) -> httpx.Response:
        """Sync handler compatible with httpx.MockTransport.

        First request (no token) -> 402 challenge.
        Retry with X-PAYMENT-TOKEN header -> 200 with resource.
        """
        token = request.headers.get("x-payment-token")
        if token is None:
            challenge = self.verifier.generate_402_response(
                recipient=self.recipient,
                chain=self.chain,
                token=self.token,
                amount=self.amount,
                expires_in_seconds=self.expires_in_seconds,
            )
            return httpx.Response(402, json=challenge.body)

        self.received_tokens.append(token)
        return httpx.Response(200, json=self.resource_payload)

    async def verify_last_payment(self) -> VerificationResult:
        """Verify the most recently received payment token on-chain."""
        assert self.received_tokens, "No payment tokens received"
        return await self.verifier.verify_payment(
            payment_token=self.received_tokens[-1],
            expected_recipient=self.recipient,
            expected_chain=self.chain,
            min_amount=self.amount,
            expected_token=self.token,
        )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _build_simulation_env(
    *,
    chain_client: FakeChainClient | None = None,
) -> tuple[ChainRegistry, WalletManager, FakeChainClient]:
    """Build Solana-only chain infrastructure shared by Buyer and Seller."""
    client = chain_client or FakeChainClient(
        chain_id=ChainId.SOLANA,
        tx_result=TransactionResult(
            success=True, tx_hash=TX_HASH, chain=ChainId.SOLANA,
        ),
    )
    reg = ChainRegistry()
    reg.register(ChainId.SOLANA, lambda c=client: c)
    reg.get(ChainId.SOLANA)  # pre-instantiate
    wm = WalletManager()
    wm.add_wallet(FakeWallet(ChainId.SOLANA, BUYER_ADDRESS))
    return reg, wm, client


def _build_buyer_seller(
    *,
    policy: PaymentPolicy | None = None,
    approval_callback: Callable[[X402PaymentDetails], Awaitable[bool]] | None = None,
    chain_client: FakeChainClient | None = None,
    expires_in_seconds: int = 300,
) -> tuple[X402Client, SellerAgent, FakeChainClient]:
    """Build a connected Buyer-Seller agent pair over Solana.

    Returns (buyer_client, seller_agent, fake_chain_client).
    """
    reg, wm, cc = _build_simulation_env(chain_client=chain_client)
    rpc = RPCManager(network=Network.DEVNET)
    seller = SellerAgent(
        X402Verifier(chain_registry=reg, rpc_manager=rpc),
        expires_in_seconds=expires_in_seconds,
    )
    buyer = X402Client(
        chain_registry=reg,
        wallet_manager=wm,
        policy=policy or PaymentPolicy(
            max_auto_amount_usd=5.0,
            require_approval_above_usd=5.0,
            max_total_amount_usd=100.0,
            allowed_chains={ChainId.SOLANA},
        ),
        approval_callback=approval_callback,
        http_client=httpx.AsyncClient(
            transport=httpx.MockTransport(seller.http_handler),
        ),
    )
    return buyer, seller, cc


# ===========================================================================
# 1. Happy Path — Buyer pays Seller and receives the resource
# ===========================================================================


class TestHappyPath:
    """Full 402 -> payment -> 200 lifecycle between Buyer and Seller agents."""

    @pytest.mark.asyncio
    async def test_seller_returns_402_challenge_without_payment_token(self):
        """Seller responds with 402 and valid challenge body when no token is present."""
        _, seller, _ = _build_buyer_seller()
        raw_request = httpx.Request("GET", RESOURCE_URL)

        response = seller.http_handler(raw_request)

        assert response.status_code == 402
        body = response.json()
        assert body["recipient"] == SELLER_ADDRESS
        assert body["chain"] == ChainId.SOLANA.value
        assert body["token"] == "USDC"
        assert body["amount"]["amount"] == PAYMENT_AMOUNT.amount
        assert body["amount"]["decimals"] == PAYMENT_AMOUNT.decimals
        assert body["amount"]["symbol"] == PAYMENT_AMOUNT.symbol
        assert "expires_at" in body

    @pytest.mark.asyncio
    async def test_seller_returns_200_with_valid_payment_token(self):
        """Seller responds with 200 and resource when a payment token is present."""
        _, seller, _ = _build_buyer_seller()
        raw_request = httpx.Request(
            "GET", RESOURCE_URL, headers={"x-payment-token": TX_HASH},
        )

        response = seller.http_handler(raw_request)

        assert response.status_code == 200
        assert response.json() == RESOURCE_PAYLOAD
        assert seller.received_tokens == [TX_HASH]

    @pytest.mark.asyncio
    async def test_buyer_pays_seller_and_receives_resource(self):
        """Buyer sends GET, receives 402, auto-pays, retries, gets 200."""
        buyer, seller, _ = _build_buyer_seller()
        resp = await buyer.request("GET", RESOURCE_URL)

        assert resp.status_code == 200
        assert resp.json() == RESOURCE_PAYLOAD

    @pytest.mark.asyncio
    async def test_seller_verification_succeeds(self):
        """After Buyer pays, Seller verifies the payment on-chain."""
        buyer, seller, _ = _build_buyer_seller()
        await buyer.request("GET", RESOURCE_URL)

        result = await seller.verify_last_payment()

        assert result.valid is True
        assert result.receipt is not None
        assert result.receipt.tx_hash == TX_HASH
        assert result.receipt.chain == ChainId.SOLANA
        assert result.receipt.recipient == SELLER_ADDRESS
        assert result.receipt.amount == PAYMENT_AMOUNT

    @pytest.mark.asyncio
    async def test_chain_client_called_with_correct_args(self):
        """FakeChainClient.send_transaction is called with Buyer wallet, Seller address, amount."""
        buyer, seller, cc = _build_buyer_seller()
        await buyer.request("GET", RESOURCE_URL)

        assert len(cc.send_calls) == 1
        wallet, to, amount = cc.send_calls[0]
        assert wallet.get_address() == BUYER_ADDRESS
        assert to == SELLER_ADDRESS
        assert amount == PAYMENT_AMOUNT

    @pytest.mark.asyncio
    async def test_seller_receives_correct_payment_token(self):
        """Seller's received_tokens list captures the tx_hash from Buyer."""
        buyer, seller, _ = _build_buyer_seller()
        await buyer.request("GET", RESOURCE_URL)

        assert len(seller.received_tokens) == 1
        assert seller.received_tokens[0] == TX_HASH


# ===========================================================================
# 2. Policy DENY — Buyer's policy blocks payment before chain interaction
# ===========================================================================


class TestPolicyDeny:
    """Buyer's PolicyEvaluator denies payment under various conditions."""

    @pytest.mark.asyncio
    async def test_blocked_domain_prevents_payment(self):
        """Seller's domain is in Buyer's blocked_domains list."""
        buyer, seller, cc = _build_buyer_seller(
            policy=PaymentPolicy(
                max_auto_amount_usd=5.0,
                require_approval_above_usd=5.0,
                blocked_domains={"seller.example.com"},
            ),
        )

        with pytest.raises(X402PaymentDeniedError, match="policy denied"):
            await buyer.request("GET", RESOURCE_URL)

        assert len(cc.send_calls) == 0
        assert len(seller.received_tokens) == 0

    @pytest.mark.asyncio
    async def test_disallowed_chain_prevents_payment(self):
        """Buyer only allows Ethereum, but Seller demands Solana."""
        buyer, seller, cc = _build_buyer_seller(
            policy=PaymentPolicy(
                max_auto_amount_usd=5.0,
                require_approval_above_usd=5.0,
                allowed_chains={ChainId.ETHEREUM},
            ),
        )

        with pytest.raises(X402PaymentDeniedError, match="policy denied"):
            await buyer.request("GET", RESOURCE_URL)

        assert len(cc.send_calls) == 0
        assert len(seller.received_tokens) == 0

    @pytest.mark.asyncio
    async def test_cumulative_limit_prevents_second_payment(self):
        """First payment succeeds ($1.0), second exceeds cumulative limit ($1.5)."""
        buyer, seller, cc = _build_buyer_seller(
            policy=PaymentPolicy(
                max_auto_amount_usd=5.0,
                require_approval_above_usd=5.0,
                max_total_amount_usd=1.5,
                allowed_chains={ChainId.SOLANA},
            ),
        )

        # First payment succeeds (cumulative: $1.0 <= $1.5)
        resp = await buyer.request("GET", RESOURCE_URL)
        assert resp.status_code == 200

        # Second payment denied (cumulative: $1.0 + $1.0 = $2.0 > $1.5)
        with pytest.raises(X402PaymentDeniedError, match="policy denied"):
            await buyer.request("GET", RESOURCE_URL)

        assert len(cc.send_calls) == 1  # Only first payment was executed


# ===========================================================================
# 3. Payment Failed — on-chain transaction fails
# ===========================================================================


class TestPaymentFailed:
    """On-chain payment fails after policy approval."""

    @pytest.mark.asyncio
    async def test_chain_returns_failure(self):
        """FakeChainClient returns success=False (e.g. insufficient funds)."""
        fail_client = FakeChainClient(
            chain_id=ChainId.SOLANA,
            tx_result=TransactionResult(
                success=False,
                tx_hash=None,
                chain=ChainId.SOLANA,
                error="insufficient funds",
            ),
        )
        buyer, seller, _ = _build_buyer_seller(chain_client=fail_client)

        with pytest.raises(X402PaymentFailedError, match="insufficient funds"):
            await buyer.request("GET", RESOURCE_URL)

        assert len(seller.received_tokens) == 0

    @pytest.mark.asyncio
    async def test_chain_raises_exception(self):
        """FakeChainClient.send_transaction raises RuntimeError."""
        error_client = FakeChainClient(chain_id=ChainId.SOLANA)
        error_client.send_transaction = AsyncMock(
            side_effect=RuntimeError("RPC connection timeout"),
        )
        buyer, seller, _ = _build_buyer_seller(chain_client=error_client)

        with pytest.raises(X402PaymentFailedError, match="transaction error"):
            await buyer.request("GET", RESOURCE_URL)

        assert len(seller.received_tokens) == 0


# ===========================================================================
# 4. Double Spend — same tx_hash rejected on second verification
# ===========================================================================


class TestDoubleSpend:
    """Seller's X402Verifier prevents replay of the same tx_hash."""

    @pytest.mark.asyncio
    async def test_same_tx_hash_rejected_on_second_verification(self):
        """First verification succeeds, second with same hash fails."""
        buyer, seller, _ = _build_buyer_seller()
        await buyer.request("GET", RESOURCE_URL)

        # First verification succeeds
        result1 = await seller.verify_last_payment()
        assert result1.valid is True

        # Same tx_hash → double spend
        result2 = await seller.verifier.verify_payment(
            payment_token=TX_HASH,
            expected_recipient=SELLER_ADDRESS,
            expected_chain=ChainId.SOLANA,
            min_amount=PAYMENT_AMOUNT,
            expected_token="USDC",
        )
        assert result2.valid is False
        assert "double spend" in result2.error.lower()

    @pytest.mark.asyncio
    async def test_different_tx_hashes_both_succeed(self):
        """Two distinct tx_hashes are each verified successfully."""
        reg, wm, cc = _build_simulation_env()
        rpc = RPCManager(network=Network.DEVNET)
        verifier = X402Verifier(chain_registry=reg, rpc_manager=rpc)

        # Pre-populate tx_store with two different transactions
        for tx_hash in ("SolFakeTx_001", "SolFakeTx_002"):
            cc._tx_store[tx_hash] = TransactionInfo(
                tx_hash=tx_hash,
                chain=ChainId.SOLANA,
                sender=BUYER_ADDRESS,
                recipient=SELLER_ADDRESS,
                amount=PAYMENT_AMOUNT,
                success=True,
                confirmations=32,
                finalized=True,
            )

        r1 = await verifier.verify_payment(
            payment_token="SolFakeTx_001",
            expected_recipient=SELLER_ADDRESS,
            expected_chain=ChainId.SOLANA,
            min_amount=PAYMENT_AMOUNT,
            expected_token="USDC",
        )
        assert r1.valid is True

        r2 = await verifier.verify_payment(
            payment_token="SolFakeTx_002",
            expected_recipient=SELLER_ADDRESS,
            expected_chain=ChainId.SOLANA,
            min_amount=PAYMENT_AMOUNT,
            expected_token="USDC",
        )
        assert r2.valid is True


# ===========================================================================
# 5. Require Approval — policy triggers approval callback
# ===========================================================================


class TestRequireApproval:
    """Buyer's policy requires explicit approval for the payment amount."""

    # Policy with low auto-pay threshold: 1 USDC ($1.0) > auto_ceiling ($0.5)
    _APPROVAL_POLICY = PaymentPolicy(
        max_auto_amount_usd=0.5,
        require_approval_above_usd=0.5,
        max_total_amount_usd=100.0,
        allowed_chains={ChainId.SOLANA},
    )

    @pytest.mark.asyncio
    async def test_approval_callback_accepts_payment(self):
        """Callback returns True → payment proceeds, resource delivered."""
        callback = AsyncMock(return_value=True)
        buyer, seller, cc = _build_buyer_seller(
            policy=self._APPROVAL_POLICY,
            approval_callback=callback,
        )

        resp = await buyer.request("GET", RESOURCE_URL)

        assert resp.status_code == 200
        callback.assert_called_once()
        # Verify the callback received correct payment details
        details: X402PaymentDetails = callback.call_args[0][0]
        assert details.recipient == SELLER_ADDRESS
        assert details.chain == ChainId.SOLANA
        assert details.amount == PAYMENT_AMOUNT
        assert len(cc.send_calls) == 1
        assert len(seller.received_tokens) == 1

    @pytest.mark.asyncio
    async def test_approval_callback_denies_payment(self):
        """Callback returns False → X402PaymentDeniedError, no chain call."""
        callback = AsyncMock(return_value=False)
        buyer, seller, cc = _build_buyer_seller(
            policy=self._APPROVAL_POLICY,
            approval_callback=callback,
        )

        with pytest.raises(X402PaymentDeniedError, match="user denied"):
            await buyer.request("GET", RESOURCE_URL)

        callback.assert_called_once()
        assert len(cc.send_calls) == 0
        assert len(seller.received_tokens) == 0

    @pytest.mark.asyncio
    async def test_no_callback_raises_denied(self):
        """No callback configured → X402PaymentDeniedError."""
        buyer, seller, cc = _build_buyer_seller(
            policy=self._APPROVAL_POLICY,
            approval_callback=None,
        )

        with pytest.raises(X402PaymentDeniedError, match="approval required"):
            await buyer.request("GET", RESOURCE_URL)

        assert len(cc.send_calls) == 0
        assert len(seller.received_tokens) == 0


# ===========================================================================
# 6. Expired Challenge — Seller's 402 challenge has already expired
# ===========================================================================


class TestExpiredChallenge:
    """Buyer rejects a 402 challenge whose expires_at is in the past."""

    @pytest.mark.asyncio
    async def test_expired_challenge_rejected(self):
        """Seller generates challenge with expires_in_seconds=-1 → Buyer refuses."""
        buyer, seller, cc = _build_buyer_seller(expires_in_seconds=-1)

        with pytest.raises(X402PaymentDeniedError, match="challenge expired"):
            await buyer.request("GET", RESOURCE_URL)

        assert len(cc.send_calls) == 0
        assert len(seller.received_tokens) == 0
