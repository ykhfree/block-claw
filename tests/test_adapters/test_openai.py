"""Tests for OpenAI adapter."""
from __future__ import annotations

import json
from unittest.mock import patch

import pytest

from blockclaw.adapters.openai import create_handler, to_openai_functions
from blockclaw.chains.registry import ChainRegistry
from blockclaw.chains.solana.client import SolanaChainClient
from blockclaw.tools.definitions import ALL_TOOLS
from blockclaw.tools.executor import ToolExecutor
from blockclaw.types import ChainId
from blockclaw.wallet.manager import WalletManager
from blockclaw.wallet.software import SoftwareWallet

_BALANCE_RESP = {"result": {"value": 1_230_000_000}}


class TestOpenAIAdapter:
    def test_to_openai_functions_returns_all_tools(self):
        fns = to_openai_functions()
        assert len(fns) == len(ALL_TOOLS)

    def test_function_schema_structure(self):
        fns = to_openai_functions()
        for fn in fns:
            assert fn["type"] == "function"
            assert "function" in fn
            func = fn["function"]
            assert "name" in func
            assert "description" in func
            assert "parameters" in func
            params = func["parameters"]
            assert params["type"] == "object"
            assert "properties" in params
            assert "required" in params

    def test_get_balance_schema(self):
        fns = to_openai_functions()
        get_bal = next(f for f in fns if f["function"]["name"] == "blockclaw_get_balance")
        params = get_bal["function"]["parameters"]
        assert "chain" in params["properties"]
        assert "chain" in params["required"]
        # address is optional, should not be in required
        assert "address" not in params["required"]

    def test_chain_enum_values(self):
        fns = to_openai_functions()
        get_bal = next(f for f in fns if f["function"]["name"] == "blockclaw_get_balance")
        chain_prop = get_bal["function"]["parameters"]["properties"]["chain"]
        assert "enum" in chain_prop
        assert "solana" in chain_prop["enum"]

    @pytest.mark.asyncio
    async def test_handler(self):
        wm = WalletManager()
        wm.add_wallet(SoftwareWallet(chain=ChainId.SOLANA))
        reg = ChainRegistry()
        reg.register(ChainId.SOLANA, SolanaChainClient)
        executor = ToolExecutor(chain_registry=reg, wallet_manager=wm)

        handler = create_handler(executor)
        tool_call = {
            "function": {
                "name": "blockclaw_get_balance",
                "arguments": json.dumps({"chain": "solana"}),
            }
        }
        client = executor._chains.get(ChainId.SOLANA)
        with patch.object(client, "_rpc_request", return_value=_BALANCE_RESP):
            result = await handler.async_handle(tool_call)
        assert "SOL" in result


class TestOpenAISyncSafety:
    @pytest.mark.asyncio
    async def test_sync_handle_in_running_loop_raises_clear_error(self):
        """Running sync handler inside event loop should raise clear error."""
        wm = WalletManager()
        wm.add_wallet(SoftwareWallet(chain=ChainId.SOLANA))
        reg = ChainRegistry()
        reg.register(ChainId.SOLANA, SolanaChainClient)
        executor = ToolExecutor(chain_registry=reg, wallet_manager=wm)
        handler = create_handler(executor)
        tool_call = {
            "function": {
                "name": "blockclaw_get_balance",
                "arguments": json.dumps({"chain": "solana"}),
            }
        }
        with pytest.raises(RuntimeError, match="async"):
            handler(tool_call)
