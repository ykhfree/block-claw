"""Tests for LLM client factory and config integration."""
from __future__ import annotations

import pytest

from blockclaw.config import BlockClawConfig


class TestConfigLLMClientType:
    def test_grok_uses_openai(self):
        cfg = BlockClawConfig(llm_provider="grok")
        assert cfg.llm_client_type == "openai"

    def test_openai_uses_openai(self):
        cfg = BlockClawConfig(llm_provider="openai")
        assert cfg.llm_client_type == "openai"

    def test_groq_uses_openai(self):
        cfg = BlockClawConfig(llm_provider="groq")
        assert cfg.llm_client_type == "openai"

    def test_claude_uses_anthropic(self):
        cfg = BlockClawConfig(llm_provider="claude")
        assert cfg.llm_client_type == "anthropic"

    def test_anthropic_uses_anthropic(self):
        cfg = BlockClawConfig(llm_provider="anthropic")
        assert cfg.llm_client_type == "anthropic"

    def test_gemini_uses_google(self):
        cfg = BlockClawConfig(llm_provider="gemini")
        assert cfg.llm_client_type == "google"

    def test_google_uses_google(self):
        cfg = BlockClawConfig(llm_provider="google")
        assert cfg.llm_client_type == "google"

    def test_unknown_provider_defaults_to_openai(self):
        cfg = BlockClawConfig(llm_provider="unknown")
        assert cfg.llm_client_type == "openai"


class TestConfigBaseURL:
    def test_grok_base_url(self):
        cfg = BlockClawConfig(llm_provider="grok")
        assert "x.ai" in cfg.get_llm_base_url()

    def test_openai_base_url(self):
        cfg = BlockClawConfig(llm_provider="openai")
        assert "openai.com" in cfg.get_llm_base_url()

    def test_groq_base_url(self):
        cfg = BlockClawConfig(llm_provider="groq")
        assert "groq.com" in cfg.get_llm_base_url()

    def test_custom_base_url_overrides(self):
        cfg = BlockClawConfig(llm_provider="grok", llm_base_url="http://localhost:8000/v1")
        assert cfg.get_llm_base_url() == "http://localhost:8000/v1"


class TestAnthropicClientToolConversion:
    """Test Anthropic tool format conversion without requiring API key."""

    def test_convert_tools(self):
        from blockclaw.llm.anthropic_client import AnthropicClient

        openai_tools = [
            {
                "type": "function",
                "function": {
                    "name": "get_balance",
                    "description": "Get balance",
                    "parameters": {
                        "type": "object",
                        "properties": {"chain": {"type": "string"}},
                        "required": ["chain"],
                    },
                },
            }
        ]
        # Call the static-like method via the class
        result = AnthropicClient._convert_tools(None, openai_tools)
        assert len(result) == 1
        assert result[0]["name"] == "get_balance"
        assert "input_schema" in result[0]
        assert result[0]["input_schema"]["properties"]["chain"]["type"] == "string"


class TestGoogleClientToolConversion:
    """Test Google tool format conversion without requiring API key."""

    def test_convert_tools(self):
        from blockclaw.llm.google_client import GoogleClient

        openai_tools = [
            {
                "type": "function",
                "function": {
                    "name": "swap_token",
                    "description": "Swap tokens",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "from_token": {"type": "string"},
                            "to_token": {"type": "string"},
                        },
                        "required": ["from_token", "to_token"],
                    },
                },
            }
        ]
        result = GoogleClient._convert_tools(None, openai_tools)
        assert len(result) == 1
        assert result[0]["name"] == "swap_token"
        assert "parameters" in result[0]
