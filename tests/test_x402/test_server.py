"""Tests for X402Verifier — server-side x402 verification."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import pytest

from blockclaw.chains.base_client import ChainClient
from blockclaw.chains.registry import ChainRegistry
from blockclaw.errors import X402VerificationError
from blockclaw.rpc.manager import RPCManager
from blockclaw.types import ChainId, Network, TokenAmount, TransactionInfo, TransactionResult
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
        # Map of tx_hash -> TransactionInfo for configurable test scenarios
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
        return TransactionResult(success=True, tx_hash="0xFake", chain=self._chain_id)

    async def swap(
        self, wallet: BaseWallet, from_token: str, to_token: str, amount: TokenAmount
    ) -> TransactionResult:
        return TransactionResult(success=False, tx_hash=None, chain=self._chain_id, error="stub")

    async def get_transaction(self, tx_hash: str) -> TransactionInfo:
        # Return configured transaction if present, otherwise return default
        if tx_hash in self._tx_store:
            return self._tx_store[tx_hash]
        return TransactionInfo(
            tx_hash=tx_hash,
            chain=self._chain_id,
            sender="0xPayer",
            recipient="0xRecipient",
            amount=TokenAmount(amount=1_000_000, decimals=6, symbol="USDC"),
            success=True,
            confirmations=12,
            finalized=True,
        )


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
    async def test_receipt_payer_from_chain(
        self, verifier: X402Verifier, sample_amount: TokenAmount
    ):
        """Payer is extracted from on-chain sender data, not a placeholder."""
        result = await verifier.verify_payment(
            payment_token="0xValidTxHash",
            expected_recipient="0xRecipient",
            expected_chain=ChainId.ETHEREUM,
            min_amount=sample_amount,
        )
        # Real payer address comes from on-chain sender field
        assert result.receipt.payer == "0xPayer"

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
    async def test_solana_chain_verification(self, sample_amount: TokenAmount):
        """Verification works for different registered chains."""
        # Build a FakeChainClient that returns a matching on-chain tx for this recipient
        sol_client = FakeChainClient(ChainId.SOLANA)
        sol_client._tx_store["SolanaTxSig123"] = TransactionInfo(
            tx_hash="SolanaTxSig123",
            chain=ChainId.SOLANA,
            sender="SolPayer",
            recipient="SolRecipient",
            amount=sample_amount,
            success=True,
            confirmations=32,
            finalized=True,
        )
        reg = ChainRegistry()
        reg.register(ChainId.SOLANA, lambda: sol_client)
        reg.get(ChainId.SOLANA)
        rpc = RPCManager(network=Network.MAINNET)
        local_verifier = X402Verifier(chain_registry=reg, rpc_manager=rpc)

        result = await local_verifier.verify_payment(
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
        amount = TokenAmount(amount=500_000, decimals=6, symbol="USDC")

        # Build a FakeChainClient with a pre-configured transaction matching the challenge
        eth_client = FakeChainClient(ChainId.ETHEREUM)
        eth_client._tx_store["0xClientPaymentTx"] = TransactionInfo(
            tx_hash="0xClientPaymentTx",
            chain=ChainId.ETHEREUM,
            sender="0xClient",
            recipient="0xServer",
            amount=amount,
            success=True,
            confirmations=12,
            finalized=True,
        )
        reg = ChainRegistry()
        reg.register(ChainId.ETHEREUM, lambda: eth_client)
        reg.get(ChainId.ETHEREUM)

        rpc = RPCManager(network=Network.MAINNET)
        verifier = X402Verifier(chain_registry=reg, rpc_manager=rpc)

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
        amount = TokenAmount(amount=100_000, decimals=6, symbol="USDC")

        # Build a FakeChainClient with pre-configured transactions for each payment
        eth_client = FakeChainClient(ChainId.ETHEREUM)
        for i in range(3):
            eth_client._tx_store[f"0xTx{i}"] = TransactionInfo(
                tx_hash=f"0xTx{i}",
                chain=ChainId.ETHEREUM,
                sender="0xClient",
                recipient="0xServer",
                amount=amount,
                success=True,
                confirmations=12,
                finalized=True,
            )
        reg = ChainRegistry()
        reg.register(ChainId.ETHEREUM, lambda: eth_client)
        reg.get(ChainId.ETHEREUM)

        rpc = RPCManager(network=Network.MAINNET)
        verifier = X402Verifier(chain_registry=reg, rpc_manager=rpc)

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


class TestVerifyPaymentOnChain:
    """Tests for real on-chain verification logic in _lookup_transaction."""

    def _make_verifier(self, client: FakeChainClient) -> X402Verifier:
        """Helper to build an X402Verifier backed by a single FakeChainClient."""
        reg = ChainRegistry()
        reg.register(client.chain_id, lambda: client)
        reg.get(client.chain_id)
        rpc = RPCManager(network=Network.MAINNET)
        return X402Verifier(chain_registry=reg, rpc_manager=rpc)

    def _store_tx(
        self,
        client: FakeChainClient,
        *,
        tx_hash: str = "0xTx",
        sender: str = "0xPayer",
        recipient: str = "0xRecipient",
        amount: TokenAmount | None = None,
        success: bool = True,
        finalized: bool = True,
        confirmations: int = 12,
    ) -> None:
        """Convenience method to insert a TransactionInfo into the client store."""
        if amount is None:
            amount = TokenAmount(amount=1_000_000, decimals=6, symbol="USDC")
        client._tx_store[tx_hash] = TransactionInfo(
            tx_hash=tx_hash,
            chain=client.chain_id,
            sender=sender,
            recipient=recipient,
            amount=amount,
            success=success,
            confirmations=confirmations,
            finalized=finalized,
        )

    @pytest.mark.asyncio
    async def test_receipt_payer_from_chain(self):
        """Payer in receipt comes from on-chain sender, not a placeholder."""
        client = FakeChainClient(ChainId.ETHEREUM)
        self._store_tx(client, tx_hash="0xTx", sender="0xRealPayer", recipient="0xRecipient")
        verifier = self._make_verifier(client)
        min_amount = TokenAmount(amount=1_000_000, decimals=6, symbol="USDC")

        result = await verifier.verify_payment(
            payment_token="0xTx",
            expected_recipient="0xRecipient",
            expected_chain=ChainId.ETHEREUM,
            min_amount=min_amount,
        )
        assert result.valid is True
        assert result.receipt.payer == "0xRealPayer"

    @pytest.mark.asyncio
    async def test_recipient_mismatch_rejected(self):
        """Transaction sent to wrong recipient is rejected."""
        client = FakeChainClient(ChainId.ETHEREUM)
        self._store_tx(
            client,
            tx_hash="0xTx",
            recipient="0xWrongRecipient",
        )
        verifier = self._make_verifier(client)
        min_amount = TokenAmount(amount=1_000_000, decimals=6, symbol="USDC")

        result = await verifier.verify_payment(
            payment_token="0xTx",
            expected_recipient="0xExpectedRecipient",
            expected_chain=ChainId.ETHEREUM,
            min_amount=min_amount,
        )
        assert result.valid is False
        assert result.receipt is None
        assert "recipient" in result.error.lower()

    @pytest.mark.asyncio
    async def test_insufficient_amount_rejected(self):
        """Transaction with amount below minimum is rejected."""
        client = FakeChainClient(ChainId.ETHEREUM)
        self._store_tx(
            client,
            tx_hash="0xTx",
            recipient="0xRecipient",
            amount=TokenAmount(amount=500_000, decimals=6, symbol="USDC"),  # Below minimum
        )
        verifier = self._make_verifier(client)
        min_amount = TokenAmount(amount=1_000_000, decimals=6, symbol="USDC")

        result = await verifier.verify_payment(
            payment_token="0xTx",
            expected_recipient="0xRecipient",
            expected_chain=ChainId.ETHEREUM,
            min_amount=min_amount,
        )
        assert result.valid is False
        assert result.receipt is None
        assert "amount" in result.error.lower()

    @pytest.mark.asyncio
    async def test_failed_tx_rejected(self):
        """Transaction that failed on-chain is rejected."""
        client = FakeChainClient(ChainId.ETHEREUM)
        self._store_tx(
            client,
            tx_hash="0xTx",
            recipient="0xRecipient",
            success=False,
        )
        verifier = self._make_verifier(client)
        min_amount = TokenAmount(amount=1_000_000, decimals=6, symbol="USDC")

        result = await verifier.verify_payment(
            payment_token="0xTx",
            expected_recipient="0xRecipient",
            expected_chain=ChainId.ETHEREUM,
            min_amount=min_amount,
        )
        assert result.valid is False
        assert result.receipt is None
        assert "success" in result.error.lower() or "failed" in result.error.lower()

    @pytest.mark.asyncio
    async def test_not_finalized_rejected(self):
        """Transaction that is not yet finalized is rejected."""
        client = FakeChainClient(ChainId.ETHEREUM)
        self._store_tx(
            client,
            tx_hash="0xTx",
            recipient="0xRecipient",
            finalized=False,
        )
        verifier = self._make_verifier(client)
        min_amount = TokenAmount(amount=1_000_000, decimals=6, symbol="USDC")

        result = await verifier.verify_payment(
            payment_token="0xTx",
            expected_recipient="0xRecipient",
            expected_chain=ChainId.ETHEREUM,
            min_amount=min_amount,
        )
        assert result.valid is False
        assert result.receipt is None
        assert "finalized" in result.error.lower()


class TestVerifyPaymentTokenValidation:
    """Tests for token type verification in verify_payment."""

    def _make_verifier(self, client: FakeChainClient) -> X402Verifier:
        reg = ChainRegistry()
        reg.register(client.chain_id, lambda: client)
        reg.get(client.chain_id)
        rpc = RPCManager(network=Network.MAINNET)
        return X402Verifier(chain_registry=reg, rpc_manager=rpc)

    @pytest.mark.asyncio
    async def test_token_mismatch_rejected(self):
        """Paying with wrong token type should fail verification."""
        client = FakeChainClient(ChainId.ETHEREUM)
        client._tx_store["0xTx"] = TransactionInfo(
            tx_hash="0xTx",
            chain=ChainId.ETHEREUM,
            sender="0xPayer",
            recipient="0xRecipient",
            amount=TokenAmount(amount=1_000_000_000_000_000_000, decimals=18, symbol="ETH"),
            success=True,
            confirmations=12,
            finalized=True,
        )
        verifier = self._make_verifier(client)
        min_amount = TokenAmount(amount=1_000_000, decimals=6, symbol="USDC")

        result = await verifier.verify_payment(
            payment_token="0xTx",
            expected_recipient="0xRecipient",
            expected_chain=ChainId.ETHEREUM,
            min_amount=min_amount,
            expected_token="USDC",
        )
        assert result.valid is False
        assert "token" in result.error.lower()

    @pytest.mark.asyncio
    async def test_token_match_succeeds(self):
        """Matching token type should pass."""
        client = FakeChainClient(ChainId.ETHEREUM)
        client._tx_store["0xTx"] = TransactionInfo(
            tx_hash="0xTx",
            chain=ChainId.ETHEREUM,
            sender="0xPayer",
            recipient="0xRecipient",
            amount=TokenAmount(amount=1_000_000, decimals=6, symbol="USDC"),
            success=True,
            confirmations=12,
            finalized=True,
        )
        verifier = self._make_verifier(client)
        min_amount = TokenAmount(amount=1_000_000, decimals=6, symbol="USDC")

        result = await verifier.verify_payment(
            payment_token="0xTx",
            expected_recipient="0xRecipient",
            expected_chain=ChainId.ETHEREUM,
            min_amount=min_amount,
            expected_token="USDC",
        )
        assert result.valid is True

    @pytest.mark.asyncio
    async def test_amount_comparison_uses_human_readable(self):
        """Amount check should compare normalized values, not raw integers."""
        client = FakeChainClient(ChainId.ETHEREUM)
        # 0.5 ETH = 5e17 wei, human_readable = 0.5
        client._tx_store["0xTx"] = TransactionInfo(
            tx_hash="0xTx",
            chain=ChainId.ETHEREUM,
            sender="0xPayer",
            recipient="0xRecipient",
            amount=TokenAmount(amount=500_000_000_000_000_000, decimals=18, symbol="ETH"),
            success=True,
            confirmations=12,
            finalized=True,
        )
        verifier = self._make_verifier(client)
        # min 1.0 USDC = 1e6 raw, human_readable = 1.0
        # Old check: 5e17 > 1e6 would PASS (wrong!)
        # New check: 0.5 < 1.0 should FAIL (correct!)
        min_amount = TokenAmount(amount=1_000_000, decimals=6, symbol="USDC")

        result = await verifier.verify_payment(
            payment_token="0xTx",
            expected_recipient="0xRecipient",
            expected_chain=ChainId.ETHEREUM,
            min_amount=min_amount,
        )
        assert result.valid is False
        assert "amount" in result.error.lower()

    @pytest.mark.asyncio
    async def test_without_expected_token_skips_token_check(self):
        """Backward compatibility: no expected_token means skip token type check."""
        client = FakeChainClient(ChainId.ETHEREUM)
        verifier = self._make_verifier(client)
        min_amount = TokenAmount(amount=1_000_000, decimals=6, symbol="USDC")

        result = await verifier.verify_payment(
            payment_token="0xTx",
            expected_recipient="0xRecipient",
            expected_chain=ChainId.ETHEREUM,
            min_amount=min_amount,
        )
        assert result.valid is True


class TestVerifyPaymentPrecision:
    """Tests for exact integer amount comparison (no float rounding)."""

    def _make_verifier(self, client: FakeChainClient) -> X402Verifier:
        reg = ChainRegistry()
        reg.register(client.chain_id, lambda: client)
        reg.get(client.chain_id)
        rpc = RPCManager(network=Network.MAINNET)
        return X402Verifier(chain_registry=reg, rpc_manager=rpc)

    @pytest.mark.asyncio
    async def test_one_wei_short_rejected(self):
        """Payment short by 1 wei must be rejected (no float rounding)."""
        client = FakeChainClient(ChainId.ETHEREUM)
        # Exactly 1 wei short of 1.0 ETH
        client._tx_store["0xTx"] = TransactionInfo(
            tx_hash="0xTx",
            chain=ChainId.ETHEREUM,
            sender="0xPayer",
            recipient="0xRecipient",
            amount=TokenAmount(
                amount=10**18 - 1, decimals=18, symbol="ETH",
            ),
            success=True,
            confirmations=12,
            finalized=True,
        )
        verifier = self._make_verifier(client)
        min_amount = TokenAmount(amount=10**18, decimals=18, symbol="ETH")

        result = await verifier.verify_payment(
            payment_token="0xTx",
            expected_recipient="0xRecipient",
            expected_chain=ChainId.ETHEREUM,
            min_amount=min_amount,
        )
        assert result.valid is False
        assert "amount" in result.error.lower()

    @pytest.mark.asyncio
    async def test_exact_amount_accepted(self):
        """Payment of exactly the minimum amount should pass."""
        client = FakeChainClient(ChainId.ETHEREUM)
        client._tx_store["0xTx"] = TransactionInfo(
            tx_hash="0xTx",
            chain=ChainId.ETHEREUM,
            sender="0xPayer",
            recipient="0xRecipient",
            amount=TokenAmount(amount=10**18, decimals=18, symbol="ETH"),
            success=True,
            confirmations=12,
            finalized=True,
        )
        verifier = self._make_verifier(client)
        min_amount = TokenAmount(amount=10**18, decimals=18, symbol="ETH")

        result = await verifier.verify_payment(
            payment_token="0xTx",
            expected_recipient="0xRecipient",
            expected_chain=ChainId.ETHEREUM,
            min_amount=min_amount,
        )
        assert result.valid is True


class TestVerifyPaymentNativeToken:
    """Tests for native token alias resolution."""

    def _make_verifier(self, client: FakeChainClient) -> X402Verifier:
        reg = ChainRegistry()
        reg.register(client.chain_id, lambda: client)
        reg.get(client.chain_id)
        rpc = RPCManager(network=Network.MAINNET)
        return X402Verifier(chain_registry=reg, rpc_manager=rpc)

    @pytest.mark.asyncio
    async def test_native_token_matches_chain_symbol(self):
        """expected_token='native' should match chain's actual symbol (e.g. SOL)."""
        client = FakeChainClient(ChainId.SOLANA)
        client._tx_store["SolTx"] = TransactionInfo(
            tx_hash="SolTx",
            chain=ChainId.SOLANA,
            sender="SolPayer",
            recipient="SolRecipient",
            amount=TokenAmount(amount=1_000_000_000, decimals=9, symbol="SOL"),
            success=True,
            confirmations=32,
            finalized=True,
        )
        verifier = self._make_verifier(client)
        min_amount = TokenAmount(amount=1_000_000_000, decimals=9, symbol="SOL")

        result = await verifier.verify_payment(
            payment_token="SolTx",
            expected_recipient="SolRecipient",
            expected_chain=ChainId.SOLANA,
            min_amount=min_amount,
            expected_token="native",
        )
        assert result.valid is True

    @pytest.mark.asyncio
    async def test_native_token_mismatch_with_wrong_chain(self):
        """expected_token='native' on ETH chain should NOT match SOL symbol."""
        client = FakeChainClient(ChainId.ETHEREUM)
        client._tx_store["0xTx"] = TransactionInfo(
            tx_hash="0xTx",
            chain=ChainId.ETHEREUM,
            sender="0xPayer",
            recipient="0xRecipient",
            amount=TokenAmount(amount=1_000_000, decimals=6, symbol="USDC"),
            success=True,
            confirmations=12,
            finalized=True,
        )
        verifier = self._make_verifier(client)
        min_amount = TokenAmount(amount=1_000_000, decimals=6, symbol="USDC")

        # native on Ethereum = ETH, but tx has USDC → mismatch
        result = await verifier.verify_payment(
            payment_token="0xTx",
            expected_recipient="0xRecipient",
            expected_chain=ChainId.ETHEREUM,
            min_amount=min_amount,
            expected_token="native",
        )
        assert result.valid is False
        assert "token" in result.error.lower()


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
