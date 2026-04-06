# BlockClaw Project Status

**Last Updated:** April 6, 2026

## 1. Project Overview
- **Project Name**: BlockClaw
- **Purpose**: AI Agent blockchain plugin — access any chain from any AI framework
- **Goal**: Let AI agents safely perform blockchain operations via natural language

---

## 2. What Has Been Built

### Plugin Architecture (3-Layer Design)

**Layer 1: Core (framework-agnostic)**
- `blockclaw/types.py` — ChainId (Solana, Ethereum, Base, Tron, Sui), TokenAmount, TransactionResult
- `blockclaw/errors.py` — Exception hierarchy
- `blockclaw/config.py` — Pydantic Settings with auto LLM provider detection
- `blockclaw/wallet/` — BaseWallet Protocol, SoftwareWallet (real keys), LedgerWallet, WalletManager (DI registry)
- `blockclaw/chains/` — ChainClient Protocol, ChainRegistry (lazy factory), 5 chain clients
- `blockclaw/rpc/` — RPCManager with per-chain/network URL management
- `blockclaw/tools/` — ToolDefinition dataclasses (6 tools), ToolExecutor, BlockClawToolkit

**Layer 2: Framework Adapters**
- `blockclaw/adapters/langchain.py` — LangChain StructuredTool conversion (working)
- `blockclaw/adapters/openai.py` — OpenAI function calling schema + handler (working)
- `blockclaw/adapters/crewai.py` — CrewAI adapter (stub)
- `blockclaw/adapters/autogen.py` — AutoGen adapter (reuses OpenAI schema)

**Layer 3: LLM Integration**
- `blockclaw/llm/base.py` — LLMClient Protocol + shared Message/ToolCall/LLMResponse types
- `blockclaw/llm/openai_client.py` — OpenAIClient (Grok, OpenAI, Groq, any OpenAI-compatible)
- `blockclaw/llm/anthropic_client.py` — AnthropicClient (Claude) with tool_use format conversion
- `blockclaw/llm/google_client.py` — GoogleClient (Gemini) with function_declarations format conversion
- `blockclaw/llm/__init__.py` — `create_llm_client()` factory (auto-selects by provider)

**Layer 4: Agent**
- `blockclaw/agent/core.py` — BlockClawAgent with LLM function calling loop (no LangGraph dependency)

---

### Chain Implementation Status

| Chain | Wallet | Balance | Transfer | Swap | Airdrop | Testnet |
|-------|--------|---------|----------|------|---------|---------|
| **Solana** | Real (solders) | Real RPC (`getBalance`) | Real RPC (`sendTransaction`) | Stub | Real RPC (`requestAirdrop`) | Devnet |
| **Ethereum** | Real (eth-account) | Real RPC (web3.py) | Real (web3.py signing) | Stub | N/A | Sepolia |
| **Base** | Real (eth-account) | Real RPC (web3.py) | Real (web3.py signing) | Stub | N/A | Sepolia |
| **Tron** | Real (tronpy) | Real RPC (tronpy) | Real (tronpy signing) | Stub | N/A | Nile |
| **Sui** | Placeholder | Real RPC (JSON-RPC) | Stub | Stub | N/A | Devnet |

### LLM Provider Status

| Provider | Status | Client |
|----------|--------|--------|
| **Grok (xAI)** | Working (tested) | OpenAIClient |
| **OpenAI** | Working | OpenAIClient |
| **Groq** | Working | OpenAIClient |
| **Claude (Anthropic)** | Implemented | AnthropicClient |
| **Gemini (Google)** | Implemented | GoogleClient |
| Any OpenAI-compatible | Working (via base_url) | OpenAIClient |

---

## 3. Current Completion: ~80%

**Completed**:
- 3-layer plugin architecture with DI support
- 5 chains with real RPC balance queries
- 4 chains with real transaction sending (Solana, Ethereum, Base, Tron)
- Solana Devnet airdrop
- 5 LLM providers (Grok, OpenAI, Claude, Gemini, Groq)
- LLM function calling agent (keyword matching replaced)
- LangChain + OpenAI framework adapters
- Real wallet key generation (Solana, Ethereum, Base, Tron)
- Wallet signing (Solana VersionedTransaction, EVM/Tron private key)
- 125 passing tests, ruff lint clean
- pyproject.toml with optional dependency groups

**Remaining**:
- DEX swap integration (Jupiter for Solana, Uniswap/1inch for EVM, SunSwap for Tron)
- Sui transaction sending
- Sui real wallet key generation (pysui)
- SPL/ERC-20/TRC-20 token balance queries
- Ledger APDU commands (currently mock)
- Long-term memory (ChromaDB)
- CrewAI adapter implementation
- MCP Server adapter

---

## 4. Tech Stack
- Python 3.10+ / pydantic / pydantic-settings
- OpenAI SDK / Anthropic SDK / Google GenAI SDK
- solders (Solana) / web3.py (Ethereum, Base) / tronpy (Tron) / JSON-RPC (Sui)
- hidapi (Ledger)
- pytest (125 tests) + ruff

---

## 5. Next Priority
1. Jupiter DEX swap integration (Solana) — free API, no key needed
2. Uniswap/1inch swap (EVM) — API key required
3. MCP Server adapter — expose BlockClaw to Claude Desktop, Cursor, etc.
4. Ledger real APDU signing

---
**Date**: 2026-04-06  
**Tests**: 125 passed  
**Work Mode**: Plugin-First + Multi-Chain + Multi-LLM
