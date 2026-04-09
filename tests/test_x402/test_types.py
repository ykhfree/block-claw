"""Tests for x402 types and error classes."""
from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import datetime, timezone

import pytest

from blockclaw.errors import (
    BlockClawError,
    X402PaymentDeniedError,
    X402PaymentFailedError,
    X402VerificationError,
)
from blockclaw.types import ChainId, Network, TokenAmount
from blockclaw.x402.types import (
    PaymentDecision,
    VerificationResult,
    X402ChallengeResponse,
    X402PaymentDetails,
    X402PaymentReceipt,
)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def sample_amount() -> TokenAmount:
    return TokenAmount(amount=1_000_000, decimals=6, symbol="USDC")


@pytest.fixture
def sample_timestamp() -> datetime:
    return datetime(2026, 4, 9, 12, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def sample_payment_details(sample_amount: TokenAmount) -> X402PaymentDetails:
    return X402PaymentDetails(
        recipient="0xRecipient",
        chain=ChainId.ETHEREUM,
        token="USDC",
        amount=sample_amount,
        network=Network.MAINNET,
        resource_url="https://api.example.com/premium",
    )


@pytest.fixture
def sample_receipt(
    sample_amount: TokenAmount,
    sample_timestamp: datetime,
) -> X402PaymentReceipt:
    return X402PaymentReceipt(
        tx_hash="0xabc123",
        chain=ChainId.ETHEREUM,
        payer="0xPayer",
        recipient="0xRecipient",
        amount=sample_amount,
        timestamp=sample_timestamp,
    )


# ---------------------------------------------------------------------------
# PaymentDecision enum
# ---------------------------------------------------------------------------

class TestPaymentDecision:
    def test_enum_values(self):
        assert PaymentDecision.AUTO_PAY == "auto_pay"
        assert PaymentDecision.REQUIRE_APPROVAL == "require_approval"
        assert PaymentDecision.DENY == "deny"

    def test_is_str_enum(self):
        assert isinstance(PaymentDecision.AUTO_PAY, str)

    def test_all_members(self):
        assert set(PaymentDecision) == {
            PaymentDecision.AUTO_PAY,
            PaymentDecision.REQUIRE_APPROVAL,
            PaymentDecision.DENY,
        }

    def test_from_value(self):
        assert PaymentDecision("auto_pay") is PaymentDecision.AUTO_PAY
        assert PaymentDecision("deny") is PaymentDecision.DENY

    def test_invalid_value_raises(self):
        with pytest.raises(ValueError):
            PaymentDecision("invalid")


# ---------------------------------------------------------------------------
# X402PaymentDetails
# ---------------------------------------------------------------------------

class TestX402PaymentDetails:
    def test_creation_all_fields(self, sample_amount: TokenAmount):
        expires = datetime(2026, 4, 10, tzinfo=timezone.utc)
        details = X402PaymentDetails(
            recipient="0xRecipient",
            chain=ChainId.BASE,
            token="USDC",
            amount=sample_amount,
            network=Network.MAINNET,
            resource_url="https://api.example.com/data",
            expires_at=expires,
            memo="test payment",
        )
        assert details.recipient == "0xRecipient"
        assert details.chain == ChainId.BASE
        assert details.token == "USDC"
        assert details.amount is sample_amount
        assert details.network == Network.MAINNET
        assert details.resource_url == "https://api.example.com/data"
        assert details.expires_at == expires
        assert details.memo == "test payment"

    def test_default_optional_fields(self, sample_payment_details: X402PaymentDetails):
        assert sample_payment_details.expires_at is None
        assert sample_payment_details.memo is None

    def test_frozen_immutability(self, sample_payment_details: X402PaymentDetails):
        with pytest.raises(FrozenInstanceError):
            sample_payment_details.recipient = "0xOther"  # type: ignore[misc]

    def test_equality(self, sample_amount: TokenAmount):
        d1 = X402PaymentDetails(
            recipient="0xR",
            chain=ChainId.SOLANA,
            token="native",
            amount=sample_amount,
            network=Network.DEVNET,
            resource_url="https://example.com",
        )
        d2 = X402PaymentDetails(
            recipient="0xR",
            chain=ChainId.SOLANA,
            token="native",
            amount=sample_amount,
            network=Network.DEVNET,
            resource_url="https://example.com",
        )
        assert d1 == d2

    def test_inequality_different_chain(self, sample_amount: TokenAmount):
        d1 = X402PaymentDetails(
            recipient="0xR",
            chain=ChainId.SOLANA,
            token="native",
            amount=sample_amount,
            network=Network.MAINNET,
            resource_url="https://example.com",
        )
        d2 = X402PaymentDetails(
            recipient="0xR",
            chain=ChainId.ETHEREUM,
            token="native",
            amount=sample_amount,
            network=Network.MAINNET,
            resource_url="https://example.com",
        )
        assert d1 != d2

    def test_hashable(self, sample_payment_details: X402PaymentDetails):
        """Frozen dataclasses are hashable and can be used in sets."""
        s = {sample_payment_details}
        assert sample_payment_details in s

    def test_all_chains_supported(self, sample_amount: TokenAmount):
        """Payment details can be created for every supported chain."""
        for chain in ChainId:
            details = X402PaymentDetails(
                recipient="addr",
                chain=chain,
                token="native",
                amount=sample_amount,
                network=Network.MAINNET,
                resource_url="https://example.com",
            )
            assert details.chain == chain


# ---------------------------------------------------------------------------
# X402PaymentReceipt
# ---------------------------------------------------------------------------

class TestX402PaymentReceipt:
    def test_creation(self, sample_receipt: X402PaymentReceipt):
        assert sample_receipt.tx_hash == "0xabc123"
        assert sample_receipt.chain == ChainId.ETHEREUM
        assert sample_receipt.payer == "0xPayer"
        assert sample_receipt.recipient == "0xRecipient"
        assert sample_receipt.amount.symbol == "USDC"
        assert sample_receipt.raw_data is None

    def test_with_raw_data(self, sample_amount: TokenAmount, sample_timestamp: datetime):
        raw = {"block": 12345, "gas_used": 21000}
        receipt = X402PaymentReceipt(
            tx_hash="0xdef456",
            chain=ChainId.BASE,
            payer="0xPayer",
            recipient="0xRecipient",
            amount=sample_amount,
            timestamp=sample_timestamp,
            raw_data=raw,
        )
        assert receipt.raw_data == {"block": 12345, "gas_used": 21000}

    def test_frozen_immutability(self, sample_receipt: X402PaymentReceipt):
        with pytest.raises(FrozenInstanceError):
            sample_receipt.tx_hash = "0xnew"  # type: ignore[misc]

    def test_raw_data_not_in_repr(self, sample_amount: TokenAmount, sample_timestamp: datetime):
        """raw_data field should be excluded from repr."""
        receipt = X402PaymentReceipt(
            tx_hash="0x1",
            chain=ChainId.SOLANA,
            payer="payer",
            recipient="recipient",
            amount=sample_amount,
            timestamp=sample_timestamp,
            raw_data={"large": "payload"},
        )
        assert "large" not in repr(receipt)

    def test_equality(self, sample_amount: TokenAmount, sample_timestamp: datetime):
        kwargs = dict(
            tx_hash="0x1",
            chain=ChainId.SOLANA,
            payer="p",
            recipient="r",
            amount=sample_amount,
            timestamp=sample_timestamp,
        )
        assert X402PaymentReceipt(**kwargs) == X402PaymentReceipt(**kwargs)

    def test_hashable(self, sample_receipt: X402PaymentReceipt):
        s = {sample_receipt}
        assert sample_receipt in s


# ---------------------------------------------------------------------------
# VerificationResult
# ---------------------------------------------------------------------------

class TestVerificationResult:
    def test_valid_result(self, sample_receipt: X402PaymentReceipt):
        result = VerificationResult(valid=True, receipt=sample_receipt)
        assert result.valid is True
        assert result.receipt is sample_receipt
        assert result.error is None

    def test_invalid_result_with_error(self):
        result = VerificationResult(valid=False, error="transaction reverted")
        assert result.valid is False
        assert result.receipt is None
        assert result.error == "transaction reverted"

    def test_default_fields(self):
        result = VerificationResult(valid=True)
        assert result.receipt is None
        assert result.error is None

    def test_frozen_immutability(self):
        result = VerificationResult(valid=True)
        with pytest.raises(FrozenInstanceError):
            result.valid = False  # type: ignore[misc]

    def test_hashable(self):
        r = VerificationResult(valid=True)
        assert r in {r}


# ---------------------------------------------------------------------------
# X402ChallengeResponse
# ---------------------------------------------------------------------------

class TestX402ChallengeResponse:
    def test_creation(self):
        headers = {"X-Payment-Token": "USDC", "X-Payment-Chain": "ethereum"}
        body = {"payment_url": "https://pay.example.com", "amount": "1.00"}
        resp = X402ChallengeResponse(status_code=402, headers=headers, body=body)
        assert resp.status_code == 402
        assert resp.headers["X-Payment-Token"] == "USDC"
        assert resp.body["amount"] == "1.00"

    def test_default_fields(self):
        resp = X402ChallengeResponse(status_code=402)
        assert resp.headers == {}
        assert resp.body == {}

    def test_frozen_immutability(self):
        resp = X402ChallengeResponse(status_code=402)
        with pytest.raises(FrozenInstanceError):
            resp.status_code = 200  # type: ignore[misc]

    def test_equality(self):
        r1 = X402ChallengeResponse(status_code=402, headers={"k": "v"}, body={"a": 1})
        r2 = X402ChallengeResponse(status_code=402, headers={"k": "v"}, body={"a": 1})
        assert r1 == r2


# ---------------------------------------------------------------------------
# x402 error classes
# ---------------------------------------------------------------------------

class TestX402PaymentDeniedError:
    def test_inherits_blockclaw_error(self):
        err = X402PaymentDeniedError(url="https://api.example.com/data")
        assert isinstance(err, BlockClawError)

    def test_message_without_reason(self):
        err = X402PaymentDeniedError(url="https://api.example.com/data")
        assert "https://api.example.com/data" in str(err)
        assert err.url == "https://api.example.com/data"
        assert err.reason == ""

    def test_message_with_reason(self):
        err = X402PaymentDeniedError(url="https://api.example.com/data", reason="exceeds budget")
        assert "exceeds budget" in str(err)
        assert err.reason == "exceeds budget"

    def test_catchable_as_base(self):
        with pytest.raises(BlockClawError):
            raise X402PaymentDeniedError(url="https://example.com")


class TestX402PaymentFailedError:
    def test_inherits_blockclaw_error(self):
        err = X402PaymentFailedError(url="https://api.example.com/data")
        assert isinstance(err, BlockClawError)

    def test_message_without_reason(self):
        err = X402PaymentFailedError(url="https://api.example.com/data")
        assert "https://api.example.com/data" in str(err)
        assert err.url == "https://api.example.com/data"
        assert err.reason == ""

    def test_message_with_reason(self):
        err = X402PaymentFailedError(
            url="https://api.example.com/data", reason="insufficient funds",
        )
        assert "insufficient funds" in str(err)
        assert err.reason == "insufficient funds"

    def test_catchable_as_base(self):
        with pytest.raises(BlockClawError):
            raise X402PaymentFailedError(url="https://example.com")


class TestX402VerificationError:
    def test_inherits_blockclaw_error(self):
        err = X402VerificationError(tx_hash="0xabc")
        assert isinstance(err, BlockClawError)

    def test_message_without_reason(self):
        err = X402VerificationError(tx_hash="0xabc")
        assert "0xabc" in str(err)
        assert err.tx_hash == "0xabc"
        assert err.reason == ""

    def test_message_with_reason(self):
        err = X402VerificationError(tx_hash="0xabc", reason="timeout")
        assert "timeout" in str(err)
        assert err.reason == "timeout"

    def test_catchable_as_base(self):
        with pytest.raises(BlockClawError):
            raise X402VerificationError(tx_hash="0xabc")


# ---------------------------------------------------------------------------
# Integration: __init__.py exports
# ---------------------------------------------------------------------------

class TestX402PackageExports:
    """Verify that the x402 package __init__.py re-exports all public types."""

    def test_all_types_importable_from_package(self):
        import blockclaw.x402 as x402_pkg

        assert hasattr(x402_pkg, "PaymentDecision")
        assert hasattr(x402_pkg, "VerificationResult")
        assert hasattr(x402_pkg, "X402ChallengeResponse")
        assert hasattr(x402_pkg, "X402PaymentDetails")
        assert hasattr(x402_pkg, "X402PaymentReceipt")

    def test_all_list_matches_exports(self):
        import blockclaw.x402 as x402_pkg

        expected = {
            "PaymentDecision",
            "PaymentPolicy",
            "PolicyEvaluator",
            "PriceFeed",
            "StablecoinPriceFeed",
            "VerificationResult",
            "X402ChallengeResponse",
            "X402Client",
            "X402PaymentDetails",
            "X402PaymentReceipt",
            "X402Verifier",
        }
        assert set(x402_pkg.__all__) == expected
