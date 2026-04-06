# BlockClaw

**AI Agent blockchain plugin — access any chain from any AI framework.**

BlockClaw lets AI agents safely perform blockchain operations through natural language.
Use it as a **plugin** for your existing AI agent, or run the **built-in agent** standalone.

## Features
- **Multi-LLM**: Grok, OpenAI, Claude, Gemini, Groq — switch provider with one env var
- **Framework-agnostic**: LangChain, OpenAI function calling, CrewAI, AutoGen, or direct SDK
- **Multi-chain**: Solana, Ethereum, Base, Tron, Sui — real RPC on all chains
- **Wallet abstraction**: Software Wallet + Ledger Hardware Wallet
- **Plugin-first**: `pip install` and import — no side effects, no stdout noise

## Quick Start

### As a standalone agent (with Grok LLM)
```bash
cp .env.example .env
# Edit .env -> set GROK_API_KEY
pip install -e ".[all,dev]"
python3 main.py
```

```
You: What is my SOL balance?
BlockClaw: Your Solana wallet has 0.0 SOL.

You: Airdrop 1 SOL
BlockClaw: Airdropped 1.0 SOL to your wallet.

You: Send 0.1 SOL to 7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU
BlockClaw: Sent 0.1 SOL. TX: 5Uj3...
```

### As a plugin for your AI agent
```python
from blockclaw import BlockClawToolkit

toolkit = BlockClawToolkit(chains=["solana", "base", "tron"])

# LangChain
tools = toolkit.get_langchain_tools()

# OpenAI function calling
functions = toolkit.get_openai_functions()
handler = toolkit.get_openai_handler()

# Direct SDK (no AI framework)
balance = await toolkit.execute("blockclaw_get_balance", chain="solana")
```

### Custom wallet injection
```python
from blockclaw import BlockClawToolkit, WalletManager
from blockclaw.wallet.software import SoftwareWallet
from blockclaw.types import ChainId

wm = WalletManager()
wm.add_wallet(SoftwareWallet(chain=ChainId.SOLANA, private_key="your_key"))
toolkit = BlockClawToolkit(chains=["solana"], wallet_manager=wm)
```

## Installation

```bash
pip install blockclaw                        # Core only
pip install blockclaw[solana]                # + Solana
pip install blockclaw[solana,evm,tron]       # + EVM + Tron
pip install blockclaw[llm-openai]            # + Grok/OpenAI/Groq
pip install blockclaw[llm-anthropic]         # + Claude
pip install blockclaw[llm-google]            # + Gemini
pip install blockclaw[llm]                   # + All LLM providers
pip install blockclaw[all]                   # Everything
pip install blockclaw[dev]                   # + test/lint tools
```

## Supported Chains

| Chain | Wallet | Balance | Transfer | Swap | Testnet |
|-------|--------|---------|----------|------|---------|
| **Solana** | Real (solders) | Real RPC | Real RPC | Stub | Devnet |
| **Ethereum** | Real (eth-account) | Real RPC (web3.py) | Real | Stub | Sepolia |
| **Base** | Real (eth-account) | Real RPC (web3.py) | Real | Stub | Sepolia |
| **Tron** | Real (tronpy) | Real RPC | Real | Stub | Nile |
| **Sui** | Placeholder | Real RPC (JSON-RPC) | Stub | Stub | Devnet |

## Supported LLM Providers

| Provider | `BLOCKCLAW_LLM_PROVIDER` | Model example | API key env var |
|----------|-------------------------|---------------|-----------------|
| **xAI (Grok)** | `grok` | `grok-3-mini` | `GROK_API_KEY` |
| **OpenAI** | `openai` | `gpt-4o` | `OPENAI_API_KEY` |
| **Anthropic (Claude)** | `claude` | `claude-sonnet-4-20250514` | `ANTHROPIC_API_KEY` |
| **Google (Gemini)** | `gemini` | `gemini-2.0-flash` | `GOOGLE_API_KEY` |
| **Groq** | `groq` | `llama-3.3-70b-versatile` | `GROQ_API_KEY` |

Any OpenAI-compatible API also works via `BLOCKCLAW_LLM_BASE_URL`.

## Configuration (.env)

```bash
# LLM Provider
BLOCKCLAW_LLM_PROVIDER=grok        # grok, openai, claude, gemini, groq
BLOCKCLAW_LLM_MODEL=grok-3-mini
GROK_API_KEY=your_key_here

# Blockchain
BLOCKCLAW_DEFAULT_CHAIN=solana
BLOCKCLAW_NETWORK=devnet
```

## Available Tools

| Tool | Description |
|------|-------------|
| `blockclaw_get_balance` | Query native/token balance |
| `blockclaw_send_transaction` | Send tokens to an address |
| `blockclaw_swap_token` | Swap tokens via DEX aggregator (stub) |
| `blockclaw_create_wallet` | Create a new software wallet |
| `blockclaw_get_wallet_info` | Get active wallet info |
| `blockclaw_airdrop` | Request free testnet tokens (Solana Devnet) |

## Architecture

```
User (natural language)
    |
[BlockClawAgent]   <- LLM function calling (Grok/OpenAI/Claude/Gemini/Groq)
    |
[BlockClawToolkit] <- Main entry point + DI container
    |
[ToolExecutor]     <- Framework-agnostic execution engine
    |                  |
[chains/]          [wallet/]
 |-- solana/        |-- base.py (Protocol)
 |-- evm/           |-- software.py
 |-- tron/          |-- ledger.py
 +-- sui/           +-- manager.py
```

External AI agents can skip BlockClawAgent and use BlockClawToolkit directly:

```
External AI Agent
    |
[adapters/]        <- LangChain, OpenAI, CrewAI wrappers
    |
[BlockClawToolkit]
```

## Tech Stack
- **Language**: Python 3.10+
- **LLM**: OpenAI SDK, Anthropic SDK, Google GenAI SDK
- **Blockchain**: solders (Solana), web3.py (Ethereum/Base), tronpy (Tron), JSON-RPC (Sui)
- **Hardware**: hidapi (Ledger)
- **Core**: pydantic, pydantic-settings
- **Testing**: pytest (125 tests), ruff

## Development

```bash
pip install -e ".[all,dev]"
pytest tests/ -v             # 125 tests
ruff check blockclaw/
python scripts/test_devnet.py  # Solana Devnet integration test
```

---

**Status**: 5-chain real RPC + Multi-LLM integration complete  
**Next**: Jupiter DEX swap (Solana), Uniswap (EVM), Ledger APDU commands, long-term memory
