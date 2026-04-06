# BlockClaw Project Status

**Last Updated:** April 6, 2026

## 1. Project Overview
- **Project Name**: BlockClaw
- **Purpose**: AI Agent blockchain plugin — access any chain from any AI framework
- **Goal**: Let AI agents safely perform blockchain operations via natural language

---

## 2. Architecture Refactoring (Completed)

Migrated from monolithic agent framework to 3-layer plugin architecture:

### Layer 1: Core (framework-agnostic)
- `blockclaw/types.py` — ChainId, Network, TokenAmount, TransactionResult
- `blockclaw/errors.py` — Exception hierarchy
- `blockclaw/config.py` — Pydantic Settings (zero side effects)
- `blockclaw/wallet/` — BaseWallet Protocol, SoftwareWallet, LedgerWallet, WalletManager
- `blockclaw/chains/` — ChainClient Protocol, ChainRegistry, Solana/EVM/Sui clients
- `blockclaw/rpc/` — RPCManager
- `blockclaw/tools/` — ToolDefinition dataclasses, ToolExecutor, BlockClawToolkit

### Layer 2: Framework Adapters
- `blockclaw/adapters/langchain.py` — LangChain StructuredTool conversion
- `blockclaw/adapters/openai.py` — OpenAI function calling schema + handler
- `blockclaw/adapters/crewai.py` — CrewAI adapter (stub)
- `blockclaw/adapters/autogen.py` — AutoGen adapter (stub)

### Layer 3: Self-contained Agent (optional)
- `blockclaw/agent/core.py` — LangGraph-based BlockClawAgent

---

## 3. Current Completion: ~60% (architecture done, implementations mock)

**Completed**:
- Full plugin architecture with DI support
- Wallet abstraction (Protocol-based, Software + Ledger)
- Multi-chain structure (Solana, Ethereum, Base, Sui)
- Framework-agnostic tool definitions
- LangChain and OpenAI adapters (working)
- 71 passing tests
- pyproject.toml with optional dependencies

**Remaining**:
- Real RPC calls (currently mock)
- Real Ledger APDU commands
- LLM-based tool selection in agent (currently keyword matching)
- ChromaDB long-term memory
- CrewAI/AutoGen adapter implementation
- Real DEX integration (Jupiter, Uniswap)

---

## 4. Tech Stack
- Python 3.10+ / pydantic / pydantic-settings
- LangGraph + LangChain (optional)
- solders (Solana) / web3.py (EVM) / hidapi (Ledger)
- pytest + ruff

---

**Next Priority**:
1. Solana real RPC integration (getBalance, sendTransaction)
2. LLM provider integration for agent tool selection
3. Jupiter DEX swap integration

---
**Date**: 2026-04-06  
**Work Mode**: Plugin-First + Safety-First
