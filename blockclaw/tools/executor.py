"""
Framework-agnostic tool executor.
Routes tool calls to the appropriate chain client and wallet manager.
No AI framework dependencies.
"""
from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable

from blockclaw.chains.registry import ChainRegistry
from blockclaw.errors import ToolNotFoundError, WalletNotFoundError
from blockclaw.types import ChainId, TokenAmount
from blockclaw.wallet.manager import WalletManager
from blockclaw.wallet.software import SoftwareWallet

logger = logging.getLogger(__name__)


class ToolExecutor:
    """Executes tool calls by dispatching to chain clients and wallet manager."""

    def __init__(self, chain_registry: ChainRegistry, wallet_manager: WalletManager):
        self._chains = chain_registry
        self._wallets = wallet_manager
        self._handlers: dict[str, Callable[..., Awaitable[str]]] = {
            "blockclaw_get_balance": self._get_balance,
            "blockclaw_send_transaction": self._send_transaction,
            "blockclaw_swap_token": self._swap_token,
            "blockclaw_create_wallet": self._create_wallet,
            "blockclaw_get_wallet_info": self._get_wallet_info,
            "blockclaw_airdrop": self._airdrop,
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
        # TODO: Fetch actual decimals from chain for the token
        decimals = 9 if chain_id == ChainId.SOLANA else 18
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

        decimals = 9 if chain_id == ChainId.SOLANA else 18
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
