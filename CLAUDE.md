# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

BlockClaw is an AI Agent blockchain plugin. It provides blockchain tools (balance, send, swap, wallet) that can be used from any AI framework (LangChain, OpenAI, etc.) or as a standalone agent. Multi-chain: Solana, Ethereum, Base, Tron, Sui. Includes x402 protocol support for HTTP 402 micropayments.

## Commands

```bash
pip install -e ".[all,dev]"          # Install with all dependencies
python3 -m pytest tests/ -v          # Run all tests
python3 -m pytest tests/test_wallet/ # Run specific test module
ruff check blockclaw/                # Lint
python3 main.py                      # Run standalone agent (interactive REPL)
```

## Architecture: 3-Layer Plugin Design

```
External AI Agent → [adapters/] → [BlockClawToolkit] → [ToolExecutor] → [chains/ + wallet/]
```

### Layer 1: Core (no framework dependencies)
- `blockclaw/types.py` — `ChainId` enum, `TokenAmount`, `TransactionResult`, `TransactionInfo` (frozen dataclasses)
- `blockclaw/errors.py` — Exception hierarchy rooted at `BlockClawError`
- `blockclaw/config.py` — `BlockClawConfig` via Pydantic Settings (loads `.env`, zero side effects)
- `blockclaw/wallet/base.py` — `BaseWallet` Protocol (not ABC). Wallets sign, they don't query balances
- `blockclaw/wallet/software.py` — `SoftwareWallet`: solders (Solana) / eth-account (EVM). Graceful fallback when optional deps missing
- `blockclaw/wallet/ledger.py` — `LedgerWallet`: HID-based Ledger communication (APDU commands still mock)
- `blockclaw/wallet/manager.py` — `WalletManager`: pure registry with DI. `add_wallet()` / `get_wallet()` / `set_active()`
- `blockclaw/chains/base_client.py` — `ChainClient` Protocol: async `get_balance`, `send_transaction`, `swap`, `get_transaction`
- `blockclaw/chains/registry.py` — `ChainRegistry`: lazy factory pattern. Chain deps imported only when used
- `blockclaw/chains/solana/client.py` — `SolanaChainClient`: real JSON-RPC via `requests`. Balance, transfer, airdrop, get_transaction implemented. Token balance and swap are stubs
- `blockclaw/chains/evm/client.py` — `EVMChainClient` (shared Ethereum + Base): real RPC via `web3.py`. Balance, transfer, get_transaction implemented. Token balance and swap are stubs
- `blockclaw/chains/tron/client.py` — `TronChainClient`: real RPC via `tronpy`. Balance, transfer, get_transaction implemented. Token balance and swap are stubs
- `blockclaw/chains/sui/client.py` — `SuiChainClient`: real JSON-RPC via `requests`. Balance and get_transaction implemented. Transfer and swap are stubs
- `blockclaw/rpc/manager.py` — `RPCManager`: per-chain/network URL management + health check
- `blockclaw/tools/definitions.py` — `ToolDefinition` / `ToolParameter` dataclasses. `ALL_TOOLS` list. Zero imports
- `blockclaw/tools/executor.py` — `ToolExecutor`: routes tool name + args to chain clients. No framework deps
- `blockclaw/tools/toolkit.py` — `BlockClawToolkit`: main entry point + DI container. Lazy adapter imports

### Layer 2: Framework Adapters (each file imports only its framework)
- `blockclaw/adapters/langchain.py` — `to_langchain_tools(executor)` → list of `StructuredTool`
- `blockclaw/adapters/openai.py` — `to_openai_functions()` → JSON schema dicts; `create_handler(executor)`
- `blockclaw/adapters/crewai.py` — Stub
- `blockclaw/adapters/autogen.py` — Delegates to OpenAI adapter

### x402 Protocol (HTTP 402 Micropayments)
- `blockclaw/x402/types.py` — `X402PaymentDetails`, `PaymentDecision`, `VerificationResult` dataclasses
- `blockclaw/x402/policy.py` — `PaymentPolicy` config + `PolicyEvaluator` (auto-pay limits, domain whitelist/blacklist, cumulative spend caps, optional `amount_usd` override)
- `blockclaw/x402/pricing.py` — `PriceFeed` Protocol + `StablecoinPriceFeed` (USDC/USDT/DAI = $1.00, unknown tokens = None)
- `blockclaw/x402/client.py` — `X402Client`: HTTP 402 detection → expires_at validation → PriceFeed USD resolution → policy evaluation → on-chain payment → retry with proof
- `blockclaw/x402/server.py` — `X402Verifier`: 402 challenge generation + double-spend prevention + real on-chain tx verification (recipient/amount/finality check via `ChainClient.get_transaction()`)

### LLM Client (multi-provider)
- `blockclaw/llm/base.py` — `LLMClient` Protocol, `Message`, `ToolCall`, `LLMResponse` dataclasses. `SYSTEM_PROMPT` constant
- `blockclaw/llm/openai_client.py` — `OpenAIClient`: OpenAI-compatible async client. Works with Grok (xAI), OpenAI, Groq via configurable `base_url`
- `blockclaw/llm/anthropic_client.py` — `AnthropicClient`: native Anthropic SDK. Translates between common message format and Anthropic's tool_use API
- `blockclaw/llm/google_client.py` — `GoogleClient`: native Google GenAI SDK. Translates between common message format and Gemini's function_declarations API
- `blockclaw/llm/client.py` — Backward-compatible re-exports from `base.py` and `openai_client.py`

### Layer 3: Agent (optional, requires openai SDK)
- `blockclaw/agent/core.py` — `BlockClawAgent`: LLM function calling loop. Sends user message + tool schemas to LLM → executes tool calls → feeds results back → repeats until text response. No LangGraph dependency

### Entry Point
- `main.py` — asyncio REPL that runs `BlockClawAgent`

## Key Design Decisions

- **Protocol over ABC** — `BaseWallet` and `ChainClient` are `typing.Protocol` with `runtime_checkable`. External code can implement without inheriting
- **Wallets don't query balances** — Balance is a ChainClient (RPC) concern, not a wallet concern
- **Tool definitions are pure data** — `definitions.py` has zero imports. Adapters wrap them for each framework
- **Lazy chain imports** — `ChainRegistry` uses factories. Solana deps not imported if only using EVM
- **No module-level side effects** — No `print()` on import. All logging via `logging.getLogger(__name__)`
- **Optional dependencies** — `blockclaw[solana]`, `blockclaw[evm]`, `blockclaw[tron]`, `blockclaw[sui]`, `blockclaw[ledger]`, `blockclaw[langchain]`, `blockclaw[llm-openai]`, `blockclaw[llm-anthropic]`, `blockclaw[llm-google]`, `blockclaw[llm]`, `blockclaw[agent]`, `blockclaw[x402]`
- **LLM provider agnostic** — OpenAI-compatible SDK (Grok, OpenAI, Groq) + native Anthropic SDK (Claude) + native Google GenAI SDK (Gemini). API key resolved from `BLOCKCLAW_LLM_API_KEY` or provider-specific env var (e.g. `GROK_API_KEY`)

## Testing

412 tests across 8 modules (test_adapters, test_agent, test_chains, test_llm, test_tools, test_wallet, test_x402, plus test_chains/test_tron). All async tests use `pytest-asyncio` with `asyncio_mode = "auto"`.
Test fixtures use `FakeWallet` and `FakeChainClient` that satisfy Protocols without any blockchain deps.
Agent tests use `unittest.mock.AsyncMock` to mock LLM responses, verifying the full function calling loop without real API calls.
x402 tests include comprehensive e2e, client, server, policy, and tool integration tests.
