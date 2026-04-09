"""Tests for x402 payment policy and evaluation logic."""
from __future__ import annotations

from blockclaw.types import ChainId, Network, TokenAmount
from blockclaw.x402.policy import PaymentPolicy, PolicyEvaluator
from blockclaw.x402.types import PaymentDecision, X402PaymentDetails

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_details(
    *,
    amount_raw: int = 1_000_000,
    decimals: int = 6,
    symbol: str = "USDC",
    chain: ChainId = ChainId.ETHEREUM,
    token: str = "USDC",
    resource_url: str = "https://api.example.com/premium",
    recipient: str = "0xRecipient",
    network: Network = Network.MAINNET,
) -> X402PaymentDetails:
    """Build an X402PaymentDetails with sensible defaults."""
    return X402PaymentDetails(
        recipient=recipient,
        chain=chain,
        token=token,
        amount=TokenAmount(amount=amount_raw, decimals=decimals, symbol=symbol),
        network=network,
        resource_url=resource_url,
    )


# ---------------------------------------------------------------------------
# PaymentPolicy defaults
# ---------------------------------------------------------------------------


class TestPaymentPolicy:
    def test_default_values(self):
        policy = PaymentPolicy()
        assert policy.max_auto_amount_usd == 1.0
        assert policy.max_total_amount_usd == 100.0
        assert policy.allowed_chains is None
        assert policy.allowed_domains is None
        assert policy.blocked_domains is None
        assert policy.allowed_tokens is None
        assert policy.require_approval_above_usd == 1.0

    def test_custom_values(self):
        policy = PaymentPolicy(
            max_auto_amount_usd=5.0,
            max_total_amount_usd=50.0,
            allowed_chains={ChainId.SOLANA, ChainId.ETHEREUM},
            allowed_domains={"api.example.com"},
            blocked_domains={"evil.com"},
            allowed_tokens={"USDC", "native"},
            require_approval_above_usd=10.0,
        )
        assert policy.max_auto_amount_usd == 5.0
        assert policy.max_total_amount_usd == 50.0
        assert policy.allowed_chains == {ChainId.SOLANA, ChainId.ETHEREUM}
        assert policy.allowed_domains == {"api.example.com"}
        assert policy.blocked_domains == {"evil.com"}
        assert policy.allowed_tokens == {"USDC", "native"}
        assert policy.require_approval_above_usd == 10.0

    def test_is_mutable(self):
        """PaymentPolicy is a regular (non-frozen) dataclass."""
        policy = PaymentPolicy()
        policy.max_auto_amount_usd = 99.0
        assert policy.max_auto_amount_usd == 99.0


# ---------------------------------------------------------------------------
# PolicyEvaluator — rule 1: blocked domain
# ---------------------------------------------------------------------------


class TestBlockedDomain:
    def test_blocked_domain_returns_deny(self):
        policy = PaymentPolicy(blocked_domains={"evil.com"})
        evaluator = PolicyEvaluator(policy)
        details = _make_details(resource_url="https://evil.com/data")
        assert evaluator.evaluate(details) is PaymentDecision.DENY

    def test_blocked_domain_subdomain_not_blocked(self):
        """Only exact domain matches are blocked."""
        policy = PaymentPolicy(blocked_domains={"evil.com"})
        evaluator = PolicyEvaluator(policy)
        details = _make_details(resource_url="https://sub.evil.com/data")
        # "sub.evil.com" != "evil.com", so not blocked
        assert evaluator.evaluate(details) is not PaymentDecision.DENY

    def test_blocked_domains_none_means_nothing_blocked(self):
        policy = PaymentPolicy(blocked_domains=None)
        evaluator = PolicyEvaluator(policy)
        details = _make_details(resource_url="https://anything.com/data")
        assert evaluator.evaluate(details) is not PaymentDecision.DENY

    def test_blocked_domain_empty_set_means_nothing_blocked(self):
        policy = PaymentPolicy(blocked_domains=set())
        evaluator = PolicyEvaluator(policy)
        details = _make_details(resource_url="https://anything.com/data")
        assert evaluator.evaluate(details) is not PaymentDecision.DENY

    def test_blocked_domain_takes_precedence_over_allowed_chain(self):
        """Even if the chain is allowed, a blocked domain still triggers DENY."""
        policy = PaymentPolicy(
            blocked_domains={"evil.com"},
            allowed_chains={ChainId.ETHEREUM},
        )
        evaluator = PolicyEvaluator(policy)
        details = _make_details(
            chain=ChainId.ETHEREUM,
            resource_url="https://evil.com/data",
        )
        assert evaluator.evaluate(details) is PaymentDecision.DENY


# ---------------------------------------------------------------------------
# PolicyEvaluator — rule 2: chain not allowed
# ---------------------------------------------------------------------------


class TestChainNotAllowed:
    def test_chain_not_in_allowed_set_returns_deny(self):
        policy = PaymentPolicy(allowed_chains={ChainId.SOLANA})
        evaluator = PolicyEvaluator(policy)
        details = _make_details(chain=ChainId.ETHEREUM)
        assert evaluator.evaluate(details) is PaymentDecision.DENY

    def test_chain_in_allowed_set_passes(self):
        policy = PaymentPolicy(allowed_chains={ChainId.ETHEREUM, ChainId.BASE})
        evaluator = PolicyEvaluator(policy)
        details = _make_details(chain=ChainId.ETHEREUM)
        assert evaluator.evaluate(details) is not PaymentDecision.DENY

    def test_allowed_chains_none_means_all_allowed(self):
        policy = PaymentPolicy(allowed_chains=None)
        evaluator = PolicyEvaluator(policy)
        for chain in ChainId:
            details = _make_details(chain=chain)
            assert evaluator.evaluate(details) is not PaymentDecision.DENY

    def test_chain_deny_takes_precedence_over_token_check(self):
        """Chain denial is checked before token check (rule 2 before rule 3)."""
        policy = PaymentPolicy(
            allowed_chains={ChainId.SOLANA},
            allowed_tokens={"USDC"},  # token is allowed, but chain isn't
        )
        evaluator = PolicyEvaluator(policy)
        details = _make_details(chain=ChainId.ETHEREUM, token="USDC")
        assert evaluator.evaluate(details) is PaymentDecision.DENY


# ---------------------------------------------------------------------------
# PolicyEvaluator — rule 3: token not allowed
# ---------------------------------------------------------------------------


class TestTokenNotAllowed:
    def test_token_not_in_allowed_set_returns_deny(self):
        policy = PaymentPolicy(allowed_tokens={"USDC"})
        evaluator = PolicyEvaluator(policy)
        details = _make_details(token="SHIB")
        assert evaluator.evaluate(details) is PaymentDecision.DENY

    def test_token_in_allowed_set_passes(self):
        policy = PaymentPolicy(allowed_tokens={"USDC", "native"})
        evaluator = PolicyEvaluator(policy)
        details = _make_details(token="USDC")
        assert evaluator.evaluate(details) is not PaymentDecision.DENY

    def test_allowed_tokens_none_means_all_allowed(self):
        policy = PaymentPolicy(allowed_tokens=None)
        evaluator = PolicyEvaluator(policy)
        details = _make_details(token="ANYTHING")
        assert evaluator.evaluate(details) is not PaymentDecision.DENY


# ---------------------------------------------------------------------------
# PolicyEvaluator — rule 4: cumulative limit exceeded
# ---------------------------------------------------------------------------


class TestCumulativeLimit:
    def test_cumulative_limit_exceeded_returns_deny(self):
        policy = PaymentPolicy(max_total_amount_usd=10.0)
        evaluator = PolicyEvaluator(policy)
        # Simulate previous spending
        evaluator.record_payment(9.5)
        # New request for 1.0 USD → total would be 10.5 > 10.0
        details = _make_details(amount_raw=1_000_000, decimals=6)  # 1.0 USD
        assert evaluator.evaluate(details) is PaymentDecision.DENY

    def test_cumulative_limit_exact_boundary_passes(self):
        """When total + amount == max_total, it is NOT exceeded."""
        policy = PaymentPolicy(max_total_amount_usd=10.0)
        evaluator = PolicyEvaluator(policy)
        evaluator.record_payment(9.0)
        # New request for exactly 1.0 USD → total == 10.0
        details = _make_details(amount_raw=1_000_000, decimals=6)  # 1.0 USD
        # Should NOT be denied (10.0 is not > 10.0)
        assert evaluator.evaluate(details) is not PaymentDecision.DENY

    def test_cumulative_limit_zero_spent(self):
        """With no prior spending, a payment under limit passes."""
        policy = PaymentPolicy(max_total_amount_usd=100.0)
        evaluator = PolicyEvaluator(policy)
        details = _make_details(amount_raw=1_000_000, decimals=6)  # 1.0 USD
        assert evaluator.evaluate(details) is not PaymentDecision.DENY

    def test_record_payment_accumulates(self):
        policy = PaymentPolicy(max_total_amount_usd=5.0)
        evaluator = PolicyEvaluator(policy)
        evaluator.record_payment(2.0)
        evaluator.record_payment(2.0)
        # Total spent: 4.0, new request 1.0 → 5.0 == limit, should pass
        details = _make_details(amount_raw=1_000_000, decimals=6)  # 1.0 USD
        assert evaluator.evaluate(details) is not PaymentDecision.DENY

        # Record that payment, total is now 5.0
        evaluator.record_payment(1.0)
        # Any additional payment should be denied
        tiny = _make_details(amount_raw=1, decimals=6)  # 0.000001 USD
        assert evaluator.evaluate(tiny) is PaymentDecision.DENY


# ---------------------------------------------------------------------------
# PolicyEvaluator — rule 5: auto-pay
# ---------------------------------------------------------------------------


class TestAutoPay:
    def test_small_amount_all_domains_allowed(self):
        """amount <= max_auto + allowed_domains=None → AUTO_PAY."""
        policy = PaymentPolicy(
            max_auto_amount_usd=1.0,
            allowed_domains=None,
        )
        evaluator = PolicyEvaluator(policy)
        details = _make_details(amount_raw=500_000, decimals=6)  # 0.5 USD
        assert evaluator.evaluate(details) is PaymentDecision.AUTO_PAY

    def test_exact_max_auto_amount_returns_auto_pay(self):
        """Boundary: amount == max_auto_amount_usd → AUTO_PAY (<=)."""
        policy = PaymentPolicy(max_auto_amount_usd=1.0, allowed_domains=None)
        evaluator = PolicyEvaluator(policy)
        details = _make_details(amount_raw=1_000_000, decimals=6)  # exactly 1.0
        assert evaluator.evaluate(details) is PaymentDecision.AUTO_PAY

    def test_small_amount_whitelisted_domain(self):
        policy = PaymentPolicy(
            max_auto_amount_usd=1.0,
            allowed_domains={"api.example.com"},
        )
        evaluator = PolicyEvaluator(policy)
        details = _make_details(
            amount_raw=500_000,
            decimals=6,
            resource_url="https://api.example.com/data",
        )
        assert evaluator.evaluate(details) is PaymentDecision.AUTO_PAY

    def test_small_amount_non_whitelisted_domain_returns_approval(self):
        """Amount is small but domain not in allowed_domains → REQUIRE_APPROVAL."""
        policy = PaymentPolicy(
            max_auto_amount_usd=1.0,
            allowed_domains={"trusted.com"},
        )
        evaluator = PolicyEvaluator(policy)
        details = _make_details(
            amount_raw=500_000,
            decimals=6,
            resource_url="https://unknown.com/data",
        )
        assert evaluator.evaluate(details) is PaymentDecision.REQUIRE_APPROVAL


# ---------------------------------------------------------------------------
# PolicyEvaluator — rule 6: require approval
# ---------------------------------------------------------------------------


class TestRequireApproval:
    def test_above_auto_threshold_returns_require_approval(self):
        policy = PaymentPolicy(max_auto_amount_usd=1.0, allowed_domains=None)
        evaluator = PolicyEvaluator(policy)
        details = _make_details(amount_raw=2_000_000, decimals=6)  # 2.0 USD
        assert evaluator.evaluate(details) is PaymentDecision.REQUIRE_APPROVAL

    def test_slightly_above_threshold(self):
        policy = PaymentPolicy(max_auto_amount_usd=1.0, allowed_domains=None)
        evaluator = PolicyEvaluator(policy)
        # 1.000001 USD — just above threshold
        details = _make_details(amount_raw=1_000_001, decimals=6)
        assert evaluator.evaluate(details) is PaymentDecision.REQUIRE_APPROVAL

    def test_require_approval_above_usd_limits_auto_pay(self):
        """When require_approval_above_usd < max_auto_amount_usd,
        the lower threshold takes precedence for auto-pay."""
        policy = PaymentPolicy(
            max_auto_amount_usd=5.0,
            require_approval_above_usd=2.0,
            allowed_domains=None,
        )
        evaluator = PolicyEvaluator(policy)
        # 1.5 USD — below both thresholds → AUTO_PAY
        details_low = _make_details(amount_raw=1_500_000, decimals=6)
        assert evaluator.evaluate(details_low) is PaymentDecision.AUTO_PAY

        # 3.0 USD — above require_approval (2.0) but below max_auto (5.0)
        details_mid = _make_details(amount_raw=3_000_000, decimals=6)
        assert evaluator.evaluate(details_mid) is PaymentDecision.REQUIRE_APPROVAL

    def test_require_approval_above_usd_defaults_match_max_auto(self):
        """Default values for both thresholds are equal (1.0)."""
        policy = PaymentPolicy()
        assert policy.max_auto_amount_usd == policy.require_approval_above_usd


# ---------------------------------------------------------------------------
# Domain extraction
# ---------------------------------------------------------------------------


class TestDomainExtraction:
    def test_https_url(self):
        domain = PolicyEvaluator._extract_domain("https://api.example.com/path")
        assert domain == "api.example.com"

    def test_http_url(self):
        domain = PolicyEvaluator._extract_domain("http://example.com/path?q=1")
        assert domain == "example.com"

    def test_url_with_port(self):
        domain = PolicyEvaluator._extract_domain("https://api.example.com:8080/data")
        assert domain == "api.example.com"

    def test_url_with_userinfo(self):
        domain = PolicyEvaluator._extract_domain("https://user:pass@host.com/x")
        assert domain == "host.com"

    def test_bare_domain_no_scheme(self):
        """Without a scheme, urlparse treats the whole thing as path."""
        domain = PolicyEvaluator._extract_domain("example.com/path")
        assert domain == ""  # no hostname extractable

    def test_empty_string(self):
        domain = PolicyEvaluator._extract_domain("")
        assert domain == ""

    def test_ip_address(self):
        domain = PolicyEvaluator._extract_domain("https://192.168.1.1/api")
        assert domain == "192.168.1.1"


# ---------------------------------------------------------------------------
# Evaluation order verification
# ---------------------------------------------------------------------------


class TestEvaluationOrder:
    """Verify that earlier rules take precedence over later ones."""

    def test_blocked_domain_before_chain_check(self):
        """Rule 1 fires before rule 2."""
        policy = PaymentPolicy(
            blocked_domains={"evil.com"},
            allowed_chains={ChainId.SOLANA},  # chain would also deny
        )
        evaluator = PolicyEvaluator(policy)
        # Chain is Ethereum (not allowed), AND domain is blocked
        details = _make_details(
            chain=ChainId.ETHEREUM,
            resource_url="https://evil.com/data",
        )
        # Should be DENY from blocked domain (rule 1), not chain (rule 2)
        assert evaluator.evaluate(details) is PaymentDecision.DENY

    def test_chain_check_before_token_check(self):
        """Rule 2 fires before rule 3."""
        policy = PaymentPolicy(
            allowed_chains={ChainId.SOLANA},
            allowed_tokens={"SHIB"},  # token would also deny
        )
        evaluator = PolicyEvaluator(policy)
        details = _make_details(
            chain=ChainId.ETHEREUM,  # not allowed
            token="USDC",  # also not allowed
        )
        # Both would deny, but chain check (rule 2) comes first
        assert evaluator.evaluate(details) is PaymentDecision.DENY

    def test_token_check_before_cumulative_limit(self):
        """Rule 3 fires before rule 4."""
        policy = PaymentPolicy(
            allowed_tokens={"USDC"},
            max_total_amount_usd=0.0,  # cumulative limit already exceeded
        )
        evaluator = PolicyEvaluator(policy)
        details = _make_details(token="SHIB")
        # Token deny (rule 3) should fire, not cumulative (rule 4)
        assert evaluator.evaluate(details) is PaymentDecision.DENY

    def test_cumulative_limit_before_auto_pay(self):
        """Rule 4 fires before rule 5."""
        policy = PaymentPolicy(
            max_auto_amount_usd=10.0,
            max_total_amount_usd=1.0,
            allowed_domains=None,
        )
        evaluator = PolicyEvaluator(policy)
        evaluator.record_payment(0.5)
        # 0.6 + 0.5 = 1.1 > 1.0, so cumulative limit exceeded
        details = _make_details(amount_raw=600_000, decimals=6)  # 0.6 USD
        assert evaluator.evaluate(details) is PaymentDecision.DENY


# ---------------------------------------------------------------------------
# Integration: full workflow
# ---------------------------------------------------------------------------


class TestIntegrationWorkflow:
    """End-to-end scenario with multiple evaluations and payments."""

    def test_full_lifecycle(self):
        policy = PaymentPolicy(
            max_auto_amount_usd=1.0,
            max_total_amount_usd=5.0,
            allowed_chains={ChainId.ETHEREUM, ChainId.BASE},
            allowed_domains={"api.trusted.com"},
            blocked_domains={"malware.io"},
            allowed_tokens={"USDC", "native"},
        )
        evaluator = PolicyEvaluator(policy)

        # 1. Blocked domain → DENY
        blocked = _make_details(resource_url="https://malware.io/data")
        assert evaluator.evaluate(blocked) is PaymentDecision.DENY

        # 2. Wrong chain → DENY
        wrong_chain = _make_details(chain=ChainId.SOLANA)
        assert evaluator.evaluate(wrong_chain) is PaymentDecision.DENY

        # 3. Wrong token → DENY
        wrong_token = _make_details(token="SHIB")
        assert evaluator.evaluate(wrong_token) is PaymentDecision.DENY

        # 4. Small amount, trusted domain → AUTO_PAY
        auto = _make_details(
            amount_raw=500_000,
            decimals=6,
            resource_url="https://api.trusted.com/v1",
        )
        assert evaluator.evaluate(auto) is PaymentDecision.AUTO_PAY
        evaluator.record_payment(0.5)

        # 5. Small amount, untrusted domain → REQUIRE_APPROVAL
        untrusted = _make_details(
            amount_raw=500_000,
            decimals=6,
            resource_url="https://unknown.com/api",
        )
        assert evaluator.evaluate(untrusted) is PaymentDecision.REQUIRE_APPROVAL

        # 6. Large amount, trusted domain → REQUIRE_APPROVAL
        large = _make_details(
            amount_raw=3_000_000,
            decimals=6,
            resource_url="https://api.trusted.com/premium",
        )
        assert evaluator.evaluate(large) is PaymentDecision.REQUIRE_APPROVAL
        evaluator.record_payment(3.0)

        # 7. Cumulative now 3.5, requesting 2.0 → 5.5 > 5.0 → DENY
        over_limit = _make_details(
            amount_raw=2_000_000,
            decimals=6,
            resource_url="https://api.trusted.com/v2",
        )
        assert evaluator.evaluate(over_limit) is PaymentDecision.DENY

        # 8. Cumulative 3.5, requesting 1.0 → 4.5 <= 5.0, small, trusted → AUTO_PAY
        still_ok = _make_details(
            amount_raw=1_000_000,
            decimals=6,
            resource_url="https://api.trusted.com/v3",
        )
        assert evaluator.evaluate(still_ok) is PaymentDecision.AUTO_PAY

    def test_default_policy_permissive(self):
        """Default policy with all Nones: small amounts auto-pay everywhere."""
        evaluator = PolicyEvaluator(PaymentPolicy())
        for chain in ChainId:
            details = _make_details(
                chain=chain,
                token="native",
                amount_raw=500_000,
                decimals=6,
                resource_url="https://any-domain.com/api",
            )
            assert evaluator.evaluate(details) is PaymentDecision.AUTO_PAY

    def test_multiple_evaluators_independent(self):
        """Two evaluators with the same policy do not share cumulative state."""
        policy = PaymentPolicy(max_total_amount_usd=2.0)
        ev1 = PolicyEvaluator(policy)
        ev2 = PolicyEvaluator(policy)

        ev1.record_payment(1.5)
        details = _make_details(amount_raw=1_000_000, decimals=6)  # 1.0 USD

        # ev1: 1.5 + 1.0 = 2.5 > 2.0 → DENY
        assert ev1.evaluate(details) is PaymentDecision.DENY
        # ev2: 0.0 + 1.0 = 1.0 <= 2.0 → not DENY
        assert ev2.evaluate(details) is not PaymentDecision.DENY


# ---------------------------------------------------------------------------
# Package export verification
# ---------------------------------------------------------------------------


class TestPolicyEvaluatorWithUsdOverride:
    """Tests for evaluate() with amount_usd override parameter."""

    def test_amount_usd_override_used_for_auto_pay(self):
        """100 SOL (human_readable=100) but amount_usd=2.0 → AUTO_PAY when limit is 5.0."""
        policy = PaymentPolicy(
            max_auto_amount_usd=5.0,
            require_approval_above_usd=5.0,
            max_total_amount_usd=1000.0,
        )
        evaluator = PolicyEvaluator(policy)
        # 100 SOL — raw quantity is way above any USD limit if taken literally
        details = _make_details(
            amount_raw=100_000_000_000,  # 100 SOL (9 decimals)
            decimals=9,
            symbol="SOL",
            token="SOL",
        )
        # Override with the actual USD value: 2.0 USD → below 5.0 ceiling → AUTO_PAY
        decision = evaluator.evaluate(details, amount_usd=2.0)
        assert decision is PaymentDecision.AUTO_PAY

    def test_amount_usd_override_used_for_cumulative_limit(self):
        """Already spent $12, new payment $5 USD → DENY when max_total=15."""
        policy = PaymentPolicy(
            max_auto_amount_usd=10.0,
            max_total_amount_usd=15.0,
        )
        evaluator = PolicyEvaluator(policy)
        evaluator.record_payment(12.0)
        # 1 ETH (human_readable=1) but actual USD value is 5.0
        details = _make_details(
            amount_raw=1_000_000_000_000_000_000,  # 1 ETH (18 decimals)
            decimals=18,
            symbol="ETH",
            token="ETH",
        )
        decision = evaluator.evaluate(details, amount_usd=5.0)
        # 12.0 + 5.0 = 17.0 > 15.0 → DENY
        assert decision is PaymentDecision.DENY

    def test_none_override_falls_back_to_human_readable(self):
        """amount_usd=None → uses details.amount.human_readable (default behaviour)."""
        policy = PaymentPolicy(max_auto_amount_usd=2.0, max_total_amount_usd=100.0)
        evaluator = PolicyEvaluator(policy)
        details = _make_details(amount_raw=1_000_000, decimals=6)  # 1.0 USDC
        # No override — falls back to human_readable=1.0
        decision = evaluator.evaluate(details, amount_usd=None)
        assert decision is PaymentDecision.AUTO_PAY

    def test_override_zero_always_auto_pays(self):
        """amount_usd=0.0 → always below every positive threshold."""
        policy = PaymentPolicy(max_auto_amount_usd=0.001, max_total_amount_usd=100.0)
        evaluator = PolicyEvaluator(policy)
        details = _make_details(amount_raw=999_999_999, decimals=6)  # large raw qty
        decision = evaluator.evaluate(details, amount_usd=0.0)
        assert decision is PaymentDecision.AUTO_PAY


class TestPolicyExports:
    """Verify that policy classes are exported from the x402 package."""

    def test_payment_policy_importable(self):
        import blockclaw.x402 as x402_pkg

        assert hasattr(x402_pkg, "PaymentPolicy")

    def test_policy_evaluator_importable(self):
        import blockclaw.x402 as x402_pkg

        assert hasattr(x402_pkg, "PolicyEvaluator")

    def test_all_list_includes_policy_classes(self):
        import blockclaw.x402 as x402_pkg

        assert "PaymentPolicy" in x402_pkg.__all__
        assert "PolicyEvaluator" in x402_pkg.__all__
