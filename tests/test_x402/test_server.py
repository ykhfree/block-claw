"""Tests for X402Verifier — server-side x402 verification."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import pytest

from blockclaw.chains.base_client import ChainClient
from blockclaw.chains.registry import ChainRegistry
from blockclaw.errors import X402VerificationError
from blockclaw.rpc.manager import RPCManager
from blockclaw.types import ChainId, Network, TokenAmount, TransactionResult
from blockclaw.wallet.base import BaseWallet
from blockclaw.x402.server import X402Verifier
from blockclaw.x402.types import VerificationResult, X402ChallengeResponse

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

    def __init__(self, chain_id: ChainId = ChainId.ETHEREUM) -> None:
        self._chain_id = chain_id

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
        return TransactionResult(success=True, tx_hash="0xFake", chain=self._chain_id)

    async def swap(
        self, wallet: BaseWallet, from_token: str, to_token: str, amount: TokenAmount
    ) -> TransactionResult:
        return TransactionResult(success=False, tx_hash=None, chain=self._chain_id, error="stub")


# Verify fakes satisfy protocols
assert isinstance(FakeWallet(ChainId.ETHEREUM), BaseWallet)
assert isinstance(FakeChainClient(), ChainClient)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def chain_registry() -> ChainRegistry:
    """Registry with Ethereum and Solana chain clients."""
    reg = ChainRegistry()
    reg.register(ChainId.ETHEREUM, lambda: FakeChainClient(ChainId.ETHEREUM))
    reg.register(ChainId.SOLANA, lambda: FakeChainClient(ChainId.SOLANA))
    # Pre-instantiate so fakes are used
    reg.get(ChainId.ETHEREUM)
    reg.get(ChainId.SOLANA)
    return reg


@pytest.fixture
def rpc_manager() -> RPCManager:
    return RPCManager(network=Network.MAINNET)


@pytest.fixture
def verifier(chain_registry: ChainRegistry, rpc_manager: RPCManager) -> X402Verifier:
    return X402Verifier(chain_registry=chain_registry, rpc_manager=rpc_manager)


@pytest.fixture
def sample_amount() -> TokenAmount:
    return TokenAmount(amount=1_000_000, decimals=6, symbol="USDC")


# ---------------------------------------------------------------------------
# generate_402_response tests
# ---------------------------------------------------------------------------


class TestGenerate402Response:
    """Tests for X402Verifier.generate_402_response."""

    def test_returns_challenge_response_type(
        self, verifier: X402Verifier, sample_amount: TokenAmount
    ):
        result = verifier.generate_402_response(
            recipient="0xRecipient",
            chain=ChainId.ETHEREUM,
            token="USDC",
            amount=sample_amount,
        )
        assert isinstance(result, X402ChallengeResponse)

    def test_status_code_is_402(self, verifier: X402Verifier, sample_amount: TokenAmount):
        result = verifier.generate_402_response(
            recipient="0xRecipient",
            chain=ChainId.ETHEREUM,
            token="USDC",
            amount=sample_amount,
        )
        assert result.status_code == 402

    def test_headers_content_type(self, verifier: X402Verifier, sample_amount: TokenAmount):
        result = verifier.generate_402_response(
            recipient="0xRecipient",
            chain=ChainId.ETHEREUM,
            token="USDC",
            amount=sample_amount,
        )
        assert result.headers == {"Content-Type": "application/json"}

    def test_body_fields(self, verifier: X402Verifier, sample_amount: TokenAmount):
        result = verifier.generate_402_response(
            recipient="0xRecipient",
            chain=ChainId.ETHEREUM,
            token="USDC",
            amount=sample_amount,
        )
        body = result.body
        assert body["recipient"] == "0xRecipient"
        assert body["chain"] == "ethereum"
        assert body["token"] == "USDC"
        assert body["amount"] == {"amount": 1_000_000, "decimals": 6, "symbol": "USDC"}
        assert body["network"] == "mainnet"

    def test_body_amount_is_dict(self, verifier: X402Verifier, sample_amount: TokenAmount):
        """Amount is serialized as a plain dict, not a TokenAmount."""
        result = verifier.generate_402_response(
            recipient="0xRecipient",
            chain=ChainId.ETHEREUM,
            token="USDC",
            amount=sample_amount,
        )
        amount_data = result.body["amount"]
        assert isinstance(amount_data, dict)
        assert amount_data["amount"] == 1_000_000
        assert amount_data["decimals"] == 6
        assert amount_data["symbol"] == "USDC"

    def test_with_memo(self, verifier: X402Verifier, sample_amount: TokenAmount):
        result = verifier.generate_402_response(
            recipient="0xRecipient",
            chain=ChainId.ETHEREUM,
            token="USDC",
            amount=sample_amount,
            memo="API access payment",
        )
        assert result.body["memo"] == "API access payment"

    def test_without_memo(self, verifier: X402Verifier, sample_amount: TokenAmount):
        result = verifier.generate_402_response(
            recipient="0xRecipient",
            chain=ChainId.ETHEREUM,
            token="USDC",
            amount=sample_amount,
        )
        assert result.body["memo"] is None

    def test_expires_at_is_iso_format(self, verifier: X402Verifier, sample_amount: TokenAmount):
        result = verifier.generate_402_response(
            recipient="0xRecipient",
            chain=ChainId.ETHEREUM,
            token="USDC",
            amount=sample_amount,
        )
        expires_at_str = result.body["expires_at"]
        # Should be parseable as ISO datetime
        parsed = datetime.fromisoformat(expires_at_str)
        assert parsed.tzinfo is not None  # Must be timezone-aware

    def test_expires_at_approximately_correct(
        self, verifier: X402Verifier, sample_amount: TokenAmount
    ):
        """expires_at should be approximately now + expires_in_seconds."""
        before = datetime.now(timezone.utc)
        result = verifier.generate_402_response(
            recipient="0xRecipient",
            chain=ChainId.ETHEREUM,
            token="USDC",
            amount=sample_amount,
            expires_in_seconds=600,
        )
        after = datetime.now(timezone.utc)

        expires_at = datetime.fromisoformat(result.body["expires_at"])
        expected_earliest = before + timedelta(seconds=600)
        expected_latest = after + timedelta(seconds=600)

        assert expected_earliest <= expires_at <= expected_latest

    def test_custom_expires_in_seconds(
        self, verifier: X402Verifier, sample_amount: TokenAmount
    ):
        """Custom expiration time is respected."""
        before = datetime.now(timezone.utc)
        result = verifier.generate_402_response(
            recipient="0xRecipient",
            chain=ChainId.ETHEREUM,
            token="USDC",
            amount=sample_amount,
            expires_in_seconds=60,
        )

        expires_at = datetime.fromisoformat(result.body["expires_at"])
        # Should be roughly 60 seconds from now, not 300
        assert expires_at < before + timedelta(seconds=120)
        assert expires_at >= before + timedelta(seconds=60)

    def test_default_network_is_mainnet(
        self, verifier: X402Verifier, sample_amount: TokenAmount
    ):
        result = verifier.generate_402_response(
            recipient="0xRecipient",
            chain=ChainId.SOLANA,
            token="native",
            amount=sample_amount,
        )
        assert result.body["network"] == "mainnet"

    def test_custom_network(self, verifier: X402Verifier, sample_amount: TokenAmount):
        result = verifier.generate_402_response(
            recipient="0xRecipient",
            chain=ChainId.SOLANA,
            token="native",
            amount=sample_amount,
            network=Network.DEVNET,
        )
        assert result.body["network"] == "devnet"

    def test_different_chains(self, verifier: X402Verifier, sample_amount: TokenAmount):
        """Challenge response correctly uses the specified chain."""
        for chain in [ChainId.ETHEREUM, ChainId.SOLANA, ChainId.BASE, ChainId.SUI]:
            result = verifier.generate_402_response(
                recipient="0xRecipient",
                chain=chain,
                token="native",
                amount=sample_amount,
            )
            assert result.body["chain"] == chain.value

    def test_body_is_json_serializable(
        self, verifier: X402Verifier, sample_amount: TokenAmount
    ):
        """Body should be JSON-serializable (no custom objects)."""
        import json

        result = verifier.generate_402_response(
            recipient="0xRecipient",
            chain=ChainId.ETHEREUM,
            token="USDC",
            amount=sample_amount,
            memo="test",
        )
        # Should not raise
        serialized = json.dumps(result.body)
        assert isinstance(serialized, str)


# ---------------------------------------------------------------------------
# verify_payment tests
# ---------------------------------------------------------------------------


class TestVerifyPaymentValidation:
    """Tests for input validation in verify_payment."""

    @pytest.mark.asyncio
    async def test_empty_tx_hash(self, verifier: X402Verifier, sample_amount: TokenAmount):
        result = await verifier.verify_payment(
            payment_token="",
            expected_recipient="0xRecipient",
            expected_chain=ChainId.ETHEREUM,
            min_amount=sample_amount,
        )
        assert result.valid is False
        assert result.receipt is None
        assert "empty" in result.error.lower()

    @pytest.mark.asyncio
    async def test_whitespace_only_tx_hash(
        self, verifier: X402Verifier, sample_amount: TokenAmount
    ):
        result = await verifier.verify_payment(
            payment_token="   ",
            expected_recipient="0xRecipient",
            expected_chain=ChainId.ETHEREUM,
            min_amount=sample_amount,
        )
        assert result.valid is False
        assert "empty" in result.error.lower()

    @pytest.mark.asyncio
    async def test_tab_only_tx_hash(self, verifier: X402Verifier, sample_amount: TokenAmount):
        result = await verifier.verify_payment(
            payment_token="\t\n",
            expected_recipient="0xRecipient",
            expected_chain=ChainId.ETHEREUM,
            min_amount=sample_amount,
        )
        assert result.valid is False
        assert "empty" in result.error.lower()


class TestVerifyPaymentDoubleSpend:
    """Tests for double-spend prevention."""

    @pytest.mark.asyncio
    async def test_same_tx_hash_rejected_on_second_use(
        self, verifier: X402Verifier, sample_amount: TokenAmount
    ):
        # First verification succeeds
        result1 = await verifier.verify_payment(
            payment_token="0xTxHash123",
            expected_recipient="0xRecipient",
            expected_chain=ChainId.ETHEREUM,
            min_amount=sample_amount,
        )
        assert result1.valid is True

        # Second verification with same tx_hash fails
        result2 = await verifier.verify_payment(
            payment_token="0xTxHash123",
            expected_recipient="0xRecipient",
            expected_chain=ChainId.ETHEREUM,
            min_amount=sample_amount,
        )
        assert result2.valid is False
        assert result2.receipt is None
        assert "double spend" in result2.error.lower()

    @pytest.mark.asyncio
    async def test_different_tx_hashes_both_succeed(
        self, verifier: X402Verifier, sample_amount: TokenAmount
    ):
        result1 = await verifier.verify_payment(
            payment_token="0xTxHashA",
            expected_recipient="0xRecipient",
            expected_chain=ChainId.ETHEREUM,
            min_amount=sample_amount,
        )
        result2 = await verifier.verify_payment(
            payment_token="0xTxHashB",
            expected_recipient="0xRecipient",
            expected_chain=ChainId.ETHEREUM,
            min_amount=sample_amount,
        )
        assert result1.valid is True
        assert result2.valid is True

    @pytest.mark.asyncio
    async def test_double_spend_includes_tx_hash_in_error(
        self, verifier: X402Verifier, sample_amount: TokenAmount
    ):
        await verifier.verify_payment(
            payment_token="0xSpecificHash",
            expected_recipient="0xRecipient",
            expected_chain=ChainId.ETHEREUM,
            min_amount=sample_amount,
        )
        result = await verifier.verify_payment(
            payment_token="0xSpecificHash",
            expected_recipient="0xRecipient",
            expected_chain=ChainId.ETHEREUM,
            min_amount=sample_amount,
        )
        assert "0xSpecificHash" in result.error


class TestVerifyPaymentChainSupport:
    """Tests for chain support validation."""

    @pytest.mark.asyncio
    async def test_unsupported_chain_returns_invalid(
        self, verifier: X402Verifier, sample_amount: TokenAmount
    ):
        """Chain not registered in ChainRegistry → invalid."""
        result = await verifier.verify_payment(
            payment_token="0xTxHash",
            expected_recipient="0xRecipient",
            expected_chain=ChainId.TRON,  # Not registered in fixture
            min_amount=sample_amount,
        )
        assert result.valid is False
        assert "chain not supported" in result.error.lower()

    @pytest.mark.asyncio
    async def test_supported_chain_succeeds(
        self, verifier: X402Verifier, sample_amount: TokenAmount
    ):
        result = await verifier.verify_payment(
            payment_token="0xTxHash",
            expected_recipient="0xRecipient",
            expected_chain=ChainId.ETHEREUM,
            min_amount=sample_amount,
        )
        assert result.valid is True


class TestVerifyPaymentValidFlow:
    """Tests for the happy-path verification flow."""

    @pytest.mark.asyncio
    async def test_valid_verification_returns_receipt(
        self, verifier: X402Verifier, sample_amount: TokenAmount
    ):
        result = await verifier.verify_payment(
            payment_token="0xValidTxHash",
            expected_recipient="0xRecipient",
            expected_chain=ChainId.ETHEREUM,
            min_amount=sample_amount,
        )
        assert result.valid is True
        assert isinstance(result, VerificationResult)
        assert result.error is None

    @pytest.mark.asyncio
    async def test_receipt_has_correct_fields(
        self, verifier: X402Verifier, sample_amount: TokenAmount
    ):
        result = await verifier.verify_payment(
            payment_token="0xValidTxHash",
            expected_recipient="0xRecipient",
            expected_chain=ChainId.ETHEREUM,
            min_amount=sample_amount,
        )
        receipt = result.receipt
        assert receipt is not None
        assert receipt.tx_hash == "0xValidTxHash"
        assert receipt.chain == ChainId.ETHEREUM
        assert receipt.recipient == "0xRecipient"
        assert receipt.amount == sample_amount
        assert isinstance(receipt.timestamp, datetime)
        assert receipt.timestamp.tzinfo is not None

    @pytest.mark.asyncio
    async def test_receipt_payer_is_placeholder(
        self, verifier: X402Verifier, sample_amount: TokenAmount
    ):
        """Skeleton implementation returns 'unknown' as payer."""
        result = await verifier.verify_payment(
            payment_token="0xValidTxHash",
            expected_recipient="0xRecipient",
            expected_chain=ChainId.ETHEREUM,
            min_amount=sample_amount,
        )
        # Skeleton payer — will be real address once on-chain lookup is implemented
        assert result.receipt.payer == "unknown"

    @pytest.mark.asyncio
    async def test_payment_token_is_stripped(
        self, verifier: X402Verifier, sample_amount: TokenAmount
    ):
        """Leading/trailing whitespace in payment_token is stripped."""
        result = await verifier.verify_payment(
            payment_token="  0xTxHash  ",
            expected_recipient="0xRecipient",
            expected_chain=ChainId.ETHEREUM,
            min_amount=sample_amount,
        )
        assert result.valid is True
        assert result.receipt.tx_hash == "0xTxHash"

    @pytest.mark.asyncio
    async def test_solana_chain_verification(
        self, verifier: X402Verifier, sample_amount: TokenAmount
    ):
        """Verification works for different registered chains."""
        result = await verifier.verify_payment(
            payment_token="SolanaTxSig123",
            expected_recipient="SolRecipient",
            expected_chain=ChainId.SOLANA,
            min_amount=sample_amount,
        )
        assert result.valid is True
        assert result.receipt.chain == ChainId.SOLANA
        assert result.receipt.recipient == "SolRecipient"


class TestVerifyPaymentInternalError:
    """Test that truly unexpected errors raise X402VerificationError."""

    @pytest.mark.asyncio
    async def test_unexpected_error_raises_verification_error(self, sample_amount: TokenAmount):
        """Internal error in _lookup_transaction raises X402VerificationError."""
        reg = ChainRegistry()
        reg.register(ChainId.ETHEREUM, lambda: FakeChainClient(ChainId.ETHEREUM))
        reg.get(ChainId.ETHEREUM)

        rpc = RPCManager(network=Network.MAINNET)
        verifier = X402Verifier(chain_registry=reg, rpc_manager=rpc)

        # Monkey-patch _lookup_transaction to raise
        async def exploding_lookup(*args, **kwargs):
            raise RuntimeError("RPC node unreachable")

        verifier._lookup_transaction = exploding_lookup  # type: ignore[assignment]

        with pytest.raises(X402VerificationError, match="unexpected error"):
            await verifier.verify_payment(
                payment_token="0xTxHash",
                expected_recipient="0xRecipient",
                expected_chain=ChainId.ETHEREUM,
                min_amount=sample_amount,
            )


# ---------------------------------------------------------------------------
# Integration tests
# ---------------------------------------------------------------------------


class TestIntegration:
    """End-to-end integration scenarios."""

    @pytest.mark.asyncio
    async def test_generate_then_verify_lifecycle(self):
        """Full cycle: generate 402 challenge, then verify a payment token."""
        reg = ChainRegistry()
        reg.register(ChainId.ETHEREUM, lambda: FakeChainClient(ChainId.ETHEREUM))
        reg.get(ChainId.ETHEREUM)

        rpc = RPCManager(network=Network.MAINNET)
        verifier = X402Verifier(chain_registry=reg, rpc_manager=rpc)

        amount = TokenAmount(amount=500_000, decimals=6, symbol="USDC")

        # Server generates a 402 challenge
        challenge = verifier.generate_402_response(
            recipient="0xServer",
            chain=ChainId.ETHEREUM,
            token="USDC",
            amount=amount,
            memo="API access fee",
        )

        assert challenge.status_code == 402
        assert challenge.body["recipient"] == "0xServer"
        assert challenge.body["memo"] == "API access fee"

        # Client pays and sends tx_hash back (simulated)
        payment_token = "0xClientPaymentTx"

        # Server verifies the payment
        result = await verifier.verify_payment(
            payment_token=payment_token,
            expected_recipient="0xServer",
            expected_chain=ChainId.ETHEREUM,
            min_amount=amount,
        )

        assert result.valid is True
        assert result.receipt.tx_hash == "0xClientPaymentTx"
        assert result.receipt.chain == ChainId.ETHEREUM
        assert result.receipt.recipient == "0xServer"
        assert result.receipt.amount == amount

    @pytest.mark.asyncio
    async def test_multiple_verifications_with_dedup(self):
        """Multiple distinct payments succeed; replay is rejected."""
        reg = ChainRegistry()
        reg.register(ChainId.ETHEREUM, lambda: FakeChainClient(ChainId.ETHEREUM))
        reg.get(ChainId.ETHEREUM)

        rpc = RPCManager(network=Network.MAINNET)
        verifier = X402Verifier(chain_registry=reg, rpc_manager=rpc)
        amount = TokenAmount(amount=100_000, decimals=6, symbol="USDC")

        # Three different payments
        for i in range(3):
            result = await verifier.verify_payment(
                payment_token=f"0xTx{i}",
                expected_recipient="0xServer",
                expected_chain=ChainId.ETHEREUM,
                min_amount=amount,
            )
            assert result.valid is True

        # Replay the first payment
        result = await verifier.verify_payment(
            payment_token="0xTx0",
            expected_recipient="0xServer",
            expected_chain=ChainId.ETHEREUM,
            min_amount=amount,
        )
        assert result.valid is False
        assert "double spend" in result.error.lower()

    @pytest.mark.asyncio
    async def test_challenge_body_parseable_by_client(self):
        """The body produced by generate_402_response can be parsed back."""
        reg = ChainRegistry()
        reg.register(ChainId.SOLANA, lambda: FakeChainClient(ChainId.SOLANA))
        reg.get(ChainId.SOLANA)

        rpc = RPCManager(network=Network.DEVNET)
        verifier = X402Verifier(chain_registry=reg, rpc_manager=rpc)
        amount = TokenAmount(amount=2_000_000_000, decimals=9, symbol="SOL")

        challenge = verifier.generate_402_response(
            recipient="SolAddr",
            chain=ChainId.SOLANA,
            token="native",
            amount=amount,
            network=Network.DEVNET,
        )

        body = challenge.body
        # Verify all fields are present and correctly typed
        assert isinstance(body["recipient"], str)
        assert ChainId(body["chain"]) == ChainId.SOLANA
        assert isinstance(body["token"], str)
        assert isinstance(body["amount"], dict)
        assert Network(body["network"]) == Network.DEVNET
        assert body["expires_at"] is not None
        datetime.fromisoformat(body["expires_at"])  # Should not raise


class TestPackageExports:
    """Verify X402Verifier is properly exported from the x402 package."""

    def test_x402_verifier_importable(self):
        import blockclaw.x402 as x402_pkg

        assert hasattr(x402_pkg, "X402Verifier")

    def test_x402_verifier_in_all(self):
        import blockclaw.x402 as x402_pkg

        assert "X402Verifier" in x402_pkg.__all__

    def test_x402_verifier_is_correct_class(self):
        from blockclaw.x402 import X402Verifier as ImportedVerifier

        assert ImportedVerifier is X402Verifier
