"""
BlockClaw — AI Agent blockchain plugin.
Access any chain from any AI framework.
"""
from blockclaw.config import BlockClawConfig
from blockclaw.tools.toolkit import BlockClawToolkit
from blockclaw.types import ChainId, Network, TokenAmount, TransactionResult
from blockclaw.wallet.base import BaseWallet
from blockclaw.wallet.manager import WalletManager

__all__ = [
    "BaseWallet",
    "BlockClawConfig",
    "BlockClawToolkit",
    "ChainId",
    "Network",
    "TokenAmount",
    "TransactionResult",
    "WalletManager",
]

__version__ = "0.1.0"


def create_agent(*args, **kwargs):
    """Lazy factory for the self-contained agent (requires langgraph)."""
    from blockclaw.agent.core import BlockClawAgent

    return BlockClawAgent(*args, **kwargs)
