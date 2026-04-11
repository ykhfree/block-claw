"""
Framework-agnostic tool executor.
Routes tool calls to the appropriate chain client and wallet manager.
No AI framework dependencies.
"""
from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING

from blockclaw.chains.registry import ChainRegistry
from blockclaw.errors import ToolNotFoundError, WalletNotFoundError
from blockclaw.types import ChainId, TokenAmount
from blockclaw.wallet.manager import WalletManager
from blockclaw.wallet.software import SoftwareWallet

if TYPE_CHECKING:
    from blockclaw.rpc.manager import RPCManager
    from blockclaw.x402.client import X402Client
    from blockclaw.x402.policy import PaymentPolicy, PolicyEvaluator
    from blockclaw.x402.server import X402Verifier

logger = logging.getLogger(__name__)


class ToolExecutor:
    """Executes tool calls by dispatching to chain clients and wallet manager."""

    def __init__(
        self,
        chain_registry: ChainRegistry,
        wallet_manager: WalletManager,
        rpc_manager: RPCManager | None = None,
    ):
        self._chains = chain_registry
        self._wallets = wallet_manager
        self._rpc_manager = rpc_manager

        # x402 lazy-init state
        self._x402_client: X402Client | None = None
        self._x402_verifier: X402Verifier | None = None
        self._x402_policy: PaymentPolicy | None = None
        self._x402_evaluator: PolicyEvaluator | None = None

        self._handlers: dict[str, Callable[..., Awaitable[str]]] = {
            "blockclaw_get_balance": self._get_balance,
            "blockclaw_send_transaction": self._send_transaction,
            "blockclaw_swap_token": self._swap_token,
            "blockclaw_create_wallet": self._create_wallet,
            "blockclaw_get_wallet_info": self._get_wallet_info,
            "blockclaw_airdrop": self._airdrop,
            "blockclaw_x402_pay": self._x402_pay,
            "blockclaw_x402_verify": self._x402_verify,
            "blockclaw_x402_policy": self._x402_policy_handler,
        }

    async def execute(self, tool_name: str, **kwargs) -> str:
        """Execute a tool by name with the given arguments. Returns a human-readable string."""
        handler = self._handlers.get(tool_name)
        if not handler:
            raise ToolNotFoundError(tool_name)
        logger.info("Executing tool: %s with args: %s", tool_name, kwargs)
        return await handler(**kwargs)

    @property
    def available_tools(self) -> list[str]:
        return list(self._handlers.keys())

    # ------------------------------------------------------------------
    # Tool handlers
    # ------------------------------------------------------------------

    async def _get_balance(
        self, chain: str, address: str | None = None, token: str = "native"
    ) -> str:
        chain_id = ChainId(chain)
        client = self._chains.get(chain_id)

        if not address:
            try:
                address = self._wallets.get_address(chain_id)
            except WalletNotFoundError:
                return f"No wallet registered for {chain}. Create one first."

        balance = await client.get_balance(address, token)
        return f"{balance.human_readable} {balance.symbol} on {chain_id.value}"

    async def _send_transaction(
        self, chain: str, to: str, amount: float, token: str = "native"
    ) -> str:
        chain_id = ChainId(chain)
        client = self._chains.get(chain_id)
        wallet = self._wallets.get_wallet(chain_id)

        # Convert human-readable amount to token amount
        decimals = _token_decimals(token, chain_id)
        symbol = token.upper() if token != "native" else chain_id.value.upper()
        token_amount = TokenAmount(
            amount=int(amount * (10**decimals)), decimals=decimals, symbol=symbol
        )

        result = await client.send_transaction(wallet, to, token_amount)
        if result.success:
            return f"Sent {amount} {symbol} to {to} on {chain_id.value}. TX: {result.tx_hash}"
        return f"Transaction failed on {chain_id.value}: {result.error}"

    async def _swap_token(
        self, chain: str, from_token: str, to_token: str, amount: float
    ) -> str:
        chain_id = ChainId(chain)
        client = self._chains.get(chain_id)
        wallet = self._wallets.get_wallet(chain_id)

        decimals = _token_decimals(from_token, chain_id)
        token_amount = TokenAmount(
            amount=int(amount * (10**decimals)), decimals=decimals, symbol=from_token.upper()
        )

        result = await client.swap(wallet, from_token, to_token, token_amount)
        if result.success:
            return (
                f"Swapped {amount} {from_token} -> {to_token} "
                f"on {chain_id.value}. TX: {result.tx_hash}"
            )
        return f"Swap failed on {chain_id.value}: {result.error}"

    async def _create_wallet(self, chain: str) -> str:
        chain_id = ChainId(chain)
        wallet = SoftwareWallet(chain=chain_id)
        self._wallets.add_wallet(wallet)
        return f"Created {chain_id.value} wallet: {wallet.get_address()}"

    async def _airdrop(self, chain: str, amount: float = 1.0) -> str:
        chain_id = ChainId(chain)
        if chain_id != ChainId.SOLANA:
            return f"Airdrop is not supported for {chain_id.value} yet."

        try:
            address = self._wallets.get_address(chain_id)
        except WalletNotFoundError:
            return f"No wallet registered for {chain}. Create one first."

        from blockclaw.chains.solana.client import SolanaChainClient

        client = self._chains.get(chain_id)
        if not isinstance(client, SolanaChainClient):
            return "Airdrop requires SolanaChainClient."

        try:
            sig = await client.request_airdrop(address, amount)
            return f"Airdropped {amount} SOL to {address}. TX: {sig}"
        except Exception as e:
            error_msg = str(e)
            if "429" in error_msg or "Too Many" in error_msg:
                return "Airdrop rate-limited. Devnet faucet is busy — try again in a minute."
            return f"Airdrop failed: {error_msg}"

    async def _get_wallet_info(self, chain: str) -> str:
        chain_id = ChainId(chain)
        try:
            info = self._wallets.get_wallet_info(chain_id)
            return (
                f"Chain: {info['chain']}, "
                f"Type: {info['type']}, "
                f"Address: {info['address']}"
            )
        except WalletNotFoundError:
            return f"No wallet registered for {chain_id.value}."

    # ------------------------------------------------------------------
    # x402 tool handlers
    # ------------------------------------------------------------------

    def _get_payment_policy(self) -> PaymentPolicy:
        """Return the shared PaymentPolicy, creating it on first access."""
        if self._x402_policy is None:
            from blockclaw.x402.policy import PaymentPolicy

            self._x402_policy = PaymentPolicy()
        return self._x402_policy

    def _get_policy_evaluator(self) -> PolicyEvaluator:
        """Return the shared PolicyEvaluator, creating it on first access."""
        if self._x402_evaluator is None:
            from blockclaw.x402.policy import PolicyEvaluator

            self._x402_evaluator = PolicyEvaluator(self._get_payment_policy())
        return self._x402_evaluator

    def _get_x402_client(self, *, force_approve: bool = False) -> X402Client:
        """Return an X402Client instance.

        When *force_approve* is ``True`` a fresh client with an auto-approve
        callback is created (not cached).  Otherwise the cached default client
        (no approval callback) is returned.
        """
        from blockclaw.x402.client import X402Client

        if force_approve:
            # Temporary client that auto-approves every payment
            return X402Client(
                chain_registry=self._chains,
                wallet_manager=self._wallets,
                policy=self._get_payment_policy(),
                approval_callback=_always_approve,
            )

        if self._x402_client is None:
            self._x402_client = X402Client(
                chain_registry=self._chains,
                wallet_manager=self._wallets,
                policy=self._get_payment_policy(),
            )
        return self._x402_client

    def _get_x402_verifier(self) -> X402Verifier:
        """Return the shared X402Verifier, creating it on first access."""
        if self._x402_verifier is None:
            from blockclaw.rpc.manager import RPCManager
            from blockclaw.x402.server import X402Verifier

            rpc = self._rpc_manager or RPCManager()
            self._x402_verifier = X402Verifier(
                chain_registry=self._chains,
                rpc_manager=rpc,
            )
        return self._x402_verifier

    async def _x402_pay(
        self, url: str, method: str = "GET", force_approve: bool = False
    ) -> str:
        """Pay for an x402-protected endpoint."""
        client = self._get_x402_client(force_approve=force_approve)
        try:
            response = await client.request(method, url)
            content_type = response.headers.get("content-type", "")

            if "application/json" in content_type:
                try:
                    import json as _json
                    body_str = _json.dumps(response.json(), indent=2)
                except Exception:
                    body_str = response.text
            else:
                body_str = response.text

            # Truncate large responses to avoid overwhelming LLM context
            max_len = 8000
            if len(body_str) > max_len:
                body_str = (
                    body_str[:max_len]
                    + f"\n... (truncated, {len(response.content)} bytes total)"
                )

            return (
                f"Request to {url} completed with status {response.status_code}.\n\n"
                f"{body_str}"
            )
        except Exception as exc:
            return f"x402 payment request failed for {url}: {exc}"

    async def _x402_verify(
        self,
        payment_token: str,
        chain: str,
        recipient: str,
        min_amount: float,
        token: str = "USDC",
    ) -> str:
        """Verify an x402 payment token against on-chain data."""
        verifier = self._get_x402_verifier()
        chain_id = ChainId(chain)

        # Build a TokenAmount from human-readable min_amount.
        # Default to 6 decimals for stablecoins (USDC/USDT), 9 for SOL, 18 for EVM native.
        decimals = _token_decimals(token, chain_id)
        min_token_amount = TokenAmount(
            amount=int(min_amount * (10**decimals)),
            decimals=decimals,
            symbol=token.upper(),
        )

        result = await verifier.verify_payment(
            payment_token=payment_token,
            expected_recipient=recipient,
            expected_chain=chain_id,
            min_amount=min_token_amount,
            expected_token=token,
        )

        if result.valid:
            receipt = result.receipt
            return (
                f"Payment verified: tx_hash={receipt.tx_hash}, "
                f"chain={receipt.chain.value}, recipient={receipt.recipient}"
            )
        return f"Payment verification failed: {result.error}"

    async def _x402_policy_handler(
        self,
        action: str,
        max_auto_amount_usd: float | None = None,
        allowed_domains: str | None = None,
        blocked_domains: str | None = None,
    ) -> str:
        """View or update the x402 payment policy."""
        policy = self._get_payment_policy()

        if action == "view":
            return _format_policy(policy)

        if action == "update":
            if max_auto_amount_usd is not None:
                policy.max_auto_amount_usd = max_auto_amount_usd
                # Keep approval threshold in sync
                policy.require_approval_above_usd = max_auto_amount_usd
            if allowed_domains is not None:
                domains = {d.strip() for d in allowed_domains.split(",") if d.strip()}
                policy.allowed_domains = domains if domains else None
            if blocked_domains is not None:
                domains = {d.strip() for d in blocked_domains.split(",") if d.strip()}
                policy.blocked_domains = domains if domains else None

            # Reset the evaluator so it picks up the mutated policy
            self._x402_evaluator = None

            return f"Policy updated. {_format_policy(policy)}"

        return f"Unknown policy action: {action}. Use 'view' or 'update'."


# ---------------------------------------------------------------------------
# Module-level helpers (not on the class to keep methods focused)
# ---------------------------------------------------------------------------


async def _always_approve(_details: object) -> bool:
    """Approval callback that always returns True (for force_approve mode)."""
    return True


def _token_decimals(token: str, chain_id: ChainId) -> int:
    """Best-effort decimal lookup for common tokens."""
    upper = token.upper()
    if upper in ("USDC", "USDT"):
        return 6
    if chain_id in (ChainId.SOLANA, ChainId.SUI):
        return 9
    if chain_id == ChainId.TRON:
        return 6
    # EVM-compatible chains (Ethereum, Base) default to 18
    return 18


def _format_policy(policy: PaymentPolicy) -> str:
    """Return a human-readable summary of a PaymentPolicy."""
    allowed = ", ".join(sorted(policy.allowed_domains)) if policy.allowed_domains else "all"
    blocked = ", ".join(sorted(policy.blocked_domains)) if policy.blocked_domains else "none"
    return (
        f"max_auto_amount_usd={policy.max_auto_amount_usd}, "
        f"max_total_amount_usd={policy.max_total_amount_usd}, "
        f"allowed_domains=[{allowed}], "
        f"blocked_domains=[{blocked}]"
    )
