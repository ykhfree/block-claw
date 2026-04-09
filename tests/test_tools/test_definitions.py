"""Tests for tool definitions."""
from __future__ import annotations

from blockclaw.tools.definitions import (
    ALL_TOOLS,
    GET_BALANCE,
    SEND_TRANSACTION,
    SWAP_TOKEN,
    CREATE_WALLET,
    GET_WALLET_INFO,
    ToolDefinition,
    ToolParameter,
)


class TestToolDefinitions:
    def test_all_tools_list_not_empty(self):
        assert len(ALL_TOOLS) == 9

    def test_all_tools_are_tool_definitions(self):
        for tool in ALL_TOOLS:
            assert isinstance(tool, ToolDefinition)

    def test_all_tools_have_unique_names(self):
        names = [t.name for t in ALL_TOOLS]
        assert len(names) == len(set(names))

    def test_blockchain_tools_have_chain_param(self):
        """All blockchain-category tools must have a chain parameter with enum."""
        blockchain_tools = [t for t in ALL_TOOLS if t.category == "blockchain"]
        assert len(blockchain_tools) > 0
        for tool in blockchain_tools:
            chain_params = [p for p in tool.parameters if p.name == "chain"]
            assert len(chain_params) == 1, f"{tool.name} missing chain param"
            assert chain_params[0].enum is not None, f"{tool.name} chain param missing enum"

    def test_get_balance_has_optional_address(self):
        addr = [p for p in GET_BALANCE.parameters if p.name == "address"][0]
        assert addr.required is False

    def test_send_transaction_has_required_to(self):
        to_param = [p for p in SEND_TRANSACTION.parameters if p.name == "to"][0]
        assert to_param.required is True

    def test_tool_parameter_frozen(self):
        p = ToolParameter("test", "string", "desc")
        try:
            p.name = "changed"  # type: ignore
            assert False, "Should not be mutable"
        except AttributeError:
            pass

    def test_tool_definition_frozen(self):
        try:
            GET_BALANCE.name = "changed"  # type: ignore
            assert False, "Should not be mutable"
        except AttributeError:
            pass
