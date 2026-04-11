"""
BlockClawToolkit — the main entry point for BlockClaw.
Provides a unified interface for both plugin and standalone usage.
"""
from __future__ import annotations

import logging

from blockclaw.chains.registry import ChainRegistry
from blockclaw.config import BlockClawConfig
from blockclaw.rpc.manager import RPCManager
from blockclaw.tools.definitions import ALL_TOOLS, ToolDefinition
from blockclaw.tools.executor import ToolExecutor
from blockclaw.types import ChainId
from blockclaw.wallet.manager import WalletManager
from blockclaw.wallet.software import SoftwareWallet

logger = logging.getLogger(__name__)


class BlockClawToolkit:
    """
    Main entry point for BlockClaw.

    Plugin usage:
        toolkit = BlockClawToolkit(chains=["solana", "base"])
        tools = toolkit.get_langchain_tools()
        functions = toolkit.get_openai_functions()

    Direct SDK usage:
        result = await toolkit.execute("blockclaw_get_balance", chain="solana")

    Standalone agent:
        from blockclaw.agent.core import BlockClawAgent
        agent = BlockClawAgent(toolkit=toolkit)
    """

    def __init__(
        self,
        chains: list[str | ChainId] | None = None,
        wallet_manager: WalletManager | None = None,
        config: BlockClawConfig | None = None,
        auto_create_wallets: bool = True,
    ):
        self._config = config or BlockClawConfig()
        self._wallet_manager = wallet_manager or WalletManager()
        self._rpc_manager = RPCManager(
            rpc_config=self._config.rpc,
            network=self._config.network,
        )
        self._chain_registry = self._build_chain_registry(chains)
        self._executor = ToolExecutor(
            self._chain_registry, self._wallet_manager, rpc_manager=self._rpc_manager,
        )

        if auto_create_wallets and not self._wallet_manager.list_wallets():
            self._auto_create_wallets(chains)

        logger.info(
            "BlockClawToolkit initialized (chains=%s)",
            [c.value for c in self._chain_registry.supported_chains],
        )

    def _build_chain_registry(self, chains: list[str | ChainId] | None) -> ChainRegistry:
        registry = ChainRegistry()
        requested = [
            ChainId(c) if isinstance(c, str) else c
            for c in (chains or self._config.enabled_chains)
        ]
        for chain_id in requested:
            if chain_id == ChainId.SOLANA:
                registry.register(chain_id, lambda: self._create_solana_client())
            elif chain_id in (ChainId.ETHEREUM, ChainId.BASE):
                registry.register(
                    chain_id,
                    lambda cid=chain_id: self._create_evm_client(cid),
                )
            elif chain_id == ChainId.SUI:
                registry.register(chain_id, lambda: self._create_sui_client())
            elif chain_id == ChainId.TRON:
                registry.register(chain_id, lambda: self._create_tron_client())
        return registry

    def _create_solana_client(self):
        from blockclaw.chains.solana.client import SolanaChainClient
        return SolanaChainClient(rpc_manager=self._rpc_manager)

    def _create_evm_client(self, chain_id: ChainId):
        from blockclaw.chains.evm.client import EVMChainClient
        return EVMChainClient(chain_id=chain_id, rpc_manager=self._rpc_manager)

    def _create_sui_client(self):
        from blockclaw.chains.sui.client import SuiChainClient
        return SuiChainClient(rpc_manager=self._rpc_manager)

    def _create_tron_client(self):
        from blockclaw.chains.tron.client import TronChainClient
        return TronChainClient(rpc_manager=self._rpc_manager)

    def _auto_create_wallets(self, chains: list[str | ChainId] | None) -> None:
        """Auto-create software wallets for enabled chains if none were provided."""
        requested = [
            ChainId(c) if isinstance(c, str) else c
            for c in (chains or self._config.enabled_chains)
        ]
        key_map = {
            ChainId.SOLANA: self._config.solana_private_key,
            ChainId.ETHEREUM: self._config.evm_private_key,
            ChainId.BASE: self._config.evm_private_key,
            ChainId.TRON: self._config.tron_private_key,
            ChainId.SUI: self._config.sui_private_key,
        }
        for chain_id in requested:
            if not self._wallet_manager.list_wallets(chain_id):
                pk = key_map.get(chain_id)
                try:
                    wallet = SoftwareWallet(chain=chain_id, private_key=pk)
                except (ValueError, Exception) as exc:
                    # Invalid key (e.g. placeholder in .env) — fall back to random wallet
                    logger.warning(
                        "Failed to load private key for %s (%s), generating random wallet",
                        chain_id.value, exc,
                    )
                    wallet = SoftwareWallet(chain=chain_id)
                self._wallet_manager.add_wallet(wallet)
                logger.debug("Auto-created wallet for %s", chain_id.value)

    # ------------------------------------------------------------------
    # Direct execution
    # ------------------------------------------------------------------

    async def execute(self, tool_name: str, **kwargs) -> str:
        """Execute a tool directly. Returns a human-readable result string."""
        return await self._executor.execute(tool_name, **kwargs)

    # ------------------------------------------------------------------
    # Framework adapters (lazy imports)
    # ------------------------------------------------------------------

    def get_langchain_tools(self) -> list:
        """Convert tools to LangChain StructuredTool instances."""
        from blockclaw.adapters.langchain import to_langchain_tools
        return to_langchain_tools(self._executor)

    def get_openai_functions(self) -> list[dict]:
        """Get tool definitions as OpenAI function-calling JSON schema."""
        from blockclaw.adapters.openai import to_openai_functions
        return to_openai_functions()

    def get_openai_handler(self):
        """Get a handler function for processing OpenAI tool_call responses."""
        from blockclaw.adapters.openai import create_handler
        return create_handler(self._executor)

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------

    @property
    def wallet_manager(self) -> WalletManager:
        return self._wallet_manager

    @property
    def chain_registry(self) -> ChainRegistry:
        return self._chain_registry

    @property
    def config(self) -> BlockClawConfig:
        return self._config

    @property
    def supported_chains(self) -> list[ChainId]:
        return self._chain_registry.supported_chains

    @property
    def tool_definitions(self) -> list[ToolDefinition]:
        return list(ALL_TOOLS)
