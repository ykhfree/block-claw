# BlockClaw

**AI Agent blockchain plugin — access any chain from any AI framework.**

BlockClaw lets AI agents safely perform blockchain operations through natural language.
Use it as a **plugin** for your existing AI agent, or run the **built-in agent** standalone.

### x402 Protocol — AI Agent Micropayments

BlockClaw implements the [x402 protocol](https://www.x402.org/) — the HTTP 402 Payment Required standard for blockchain micropayments. AI agents can **automatically pay** for premium API access and **verify payments** on-chain, enabling a new economy where agents transact autonomously.

```
Agent → HTTP Request → 402 Payment Required → On-chain Payment → Retry with Proof → Response
```

- **Client SDK**: Detect 402 challenges, evaluate spending policy, pay on-chain, retry with proof — all in one `await client.request()`
- **Server SDK**: Generate 402 challenges, verify payment tokens on-chain (recipient/amount/finality), prevent double-spend — framework-agnostic
- **Policy Engine**: Auto-pay limits, cumulative spend caps, domain whitelist/blacklist, chain/token restrictions, USD price resolution via PriceFeed
- **Multi-chain**: Pay with USDC/USDT on Ethereum, Base, Solana, Tron, Sui

> ```
> You: Pay for https://api.premium.ai/data
> BlockClaw: 402 Payment Required → Paid 0.50 USDC on Base → Got data.
> ```

## Features
- **Multi-LLM**: Grok, OpenAI, Claude, Gemini, Groq — switch provider with one env var
- **Framework-agnostic**: LangChain, OpenAI function calling, or direct SDK (CrewAI, AutoGen adapters coming soon)
- **Multi-chain**: Solana, Ethereum, Base, Tron, Sui — real RPC on all chains
- **Wallet abstraction**: Software Wallet (Ledger Hardware Wallet experimental — APDU stub)
- **x402 Protocol**: HTTP 402 Payment Required based blockchain micropayments (client + server SDK)
- **Plugin-first**: `pip install` and import — no side effects, no stdout noise

## Quick Start

### As a standalone agent (with Grok LLM)
```bash
git clone https://github.com/ykhfree/block-claw.git && cd block-claw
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

You: Pay for https://api.premium.ai/data
BlockClaw: 402 Payment Required → Paid 0.50 USDC → Got data.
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
# From GitHub (core only)
pip install "git+https://github.com/ykhfree/block-claw.git"

# With optional dependencies
pip install "git+https://github.com/ykhfree/block-claw.git#egg=blockclaw[solana]"
pip install "git+https://github.com/ykhfree/block-claw.git#egg=blockclaw[solana,evm,tron]"
pip install "git+https://github.com/ykhfree/block-claw.git#egg=blockclaw[x402]"
pip install "git+https://github.com/ykhfree/block-claw.git#egg=blockclaw[llm]"
pip install "git+https://github.com/ykhfree/block-claw.git#egg=blockclaw[all]"

# From source (development)
git clone https://github.com/ykhfree/block-claw.git
cd block-claw
pip install -e ".[all,dev]"
```

<details>
<summary>Optional dependency groups</summary>

| Group | Description |
|-------|-------------|
| `solana` | Solana (solders, solana) |
| `evm` | Ethereum, Base (web3.py, eth-account) |
| `tron` | Tron (tronpy) |
| `sui` | Sui (pysui) |
| `x402` | HTTP 402 protocol (httpx) |
| `llm-openai` | Grok, OpenAI, Groq |
| `llm-anthropic` | Claude |
| `llm-google` | Gemini |
| `llm` | All LLM providers |
| `ledger` | Ledger hardware wallet (hidapi) |
| `all` | Everything above |
| `dev` | pytest, ruff |

</details>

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
| **xAI (Grok)** | `grok` | `grok-4-fast` | `GROK_API_KEY` |
| **OpenAI** | `openai` | `gpt-5` | `OPENAI_API_KEY` |
| **Anthropic (Claude)** | `claude` | `claude-sonnet-4-20250514` | `ANTHROPIC_API_KEY` |
| **Google (Gemini)** | `gemini` | `gemini-2.5-flash` | `GOOGLE_API_KEY` |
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
BLOCKCLAW_NETWORK=devnet            # devnet, testnet, mainnet

# Wallet private keys (optional — auto-generated if omitted)
BLOCKCLAW_SOLANA_PRIVATE_KEY=your_solana_base58_private_key_here
BLOCKCLAW_EVM_PRIVATE_KEY=your_0x_private_key_here
```

## Available Tools

| Tool | Description | Category |
|------|-------------|----------|
| `blockclaw_get_balance` | Query native/token balance | blockchain |
| `blockclaw_send_transaction` | Send tokens to an address | blockchain |
| `blockclaw_swap_token` | Swap tokens via DEX aggregator (stub) | blockchain |
| `blockclaw_create_wallet` | Create a new software wallet | blockchain |
| `blockclaw_get_wallet_info` | Get active wallet info | blockchain |
| `blockclaw_airdrop` | Request free testnet tokens (Solana Devnet) | blockchain |
| `blockclaw_x402_pay` | Pay for x402-protected endpoint | x402 |
| `blockclaw_x402_verify` | Verify x402 payment token | x402 |
| `blockclaw_x402_policy` | View/update x402 payment policy | x402 |

## Architecture

```
User (natural language)
    |
[BlockClawAgent]   <- LLM function calling (Grok/OpenAI/Claude/Gemini/Groq)
    |
[BlockClawToolkit] <- Main entry point + DI container
    |
[ToolExecutor]     <- Framework-agnostic execution engine
    |                  |                |              |
[chains/]          [wallet/]        [x402/]        [rpc/]
 |-- solana/        |-- base.py      |-- client.py   +-- manager.py (RPCManager)
 |-- evm/           |-- software.py  |-- server.py
 |-- tron/          |-- ledger.py    |-- policy.py
 +-- sui/           +-- manager.py   |-- pricing.py
                                     +-- types.py
```

External AI agents can skip BlockClawAgent and use BlockClawToolkit directly:

```
External AI Agent
    |
[adapters/]        <- LangChain, OpenAI wrappers (CrewAI/AutoGen: coming soon)
    |
[BlockClawToolkit]
```

## x402 Protocol (HTTP 402 Micropayments)

BlockClaw supports the [x402 protocol](https://www.x402.org/) — AI agents can pay for API access and verify payments on-chain.

### Via Agent (natural language)
```
You: Pay for https://api.premium.ai/data
BlockClaw: Received 402 Payment Required. Paying 0.50 USDC on Base... Done.
           Response: {"data": [...]}

You: Show my payment policy
BlockClaw: Auto-pay limit: $1.00 | Total limit: $100.00 | Spent: $0.50
```

### Via SDK (direct tool call)
```python
toolkit = BlockClawToolkit(chains=["base"])

# Pay for x402-protected endpoint
result = await toolkit.execute("blockclaw_x402_pay", url="https://api.example.com/data")

# View spending policy
policy = await toolkit.execute("blockclaw_x402_policy", action="view")
```

### Client: consume x402-protected APIs

```python
from blockclaw import BlockClawToolkit
from blockclaw.x402 import X402Client, PaymentPolicy, StablecoinPriceFeed

toolkit = BlockClawToolkit(chains=["ethereum", "base"])

client = X402Client(
    chain_registry=toolkit.chain_registry,
    wallet_manager=toolkit.wallet_manager,
    policy=PaymentPolicy(max_auto_amount_usd=1.0),
    price_feed=StablecoinPriceFeed(),  # USDC/USDT = $1.00
)

# Automatically handles 402 → pay → retry
response = await client.request("GET", "https://api.example.com/premium")
```

### Server: verify payments (SDK, no framework dependency)

```python
from blockclaw.x402 import X402Verifier
from blockclaw.types import ChainId, TokenAmount

verifier = X402Verifier(chain_registry, rpc_manager)

# Generate 402 challenge
challenge = verifier.generate_402_response(
    recipient="0x...", chain=ChainId.ETHEREUM,
    token="USDC", amount=TokenAmount(1_000_000, 6, "USDC"),
)

# Verify payment token from client
result = await verifier.verify_payment(
    payment_token=request.headers["X-PAYMENT-TOKEN"],
    expected_recipient="0x...",
    expected_chain=ChainId.ETHEREUM,
    min_amount=TokenAmount(1_000_000, 6, "USDC"),
)
```

### Agent-to-Agent Transaction Simulation (Test)

End-to-end simulation of Buyer-Seller agent interactions via the x402 protocol over Solana (`tests/test_x402/test_agent_simulation.py`).

```
BuyerAgent (X402Client) ←→ MockTransport ←→ SellerAgent (X402Verifier)
                         ↕                           ↕
                   Shared FakeChainClient (Solana)
```

| Scenario | Description |
|----------|-------------|
| **Happy Path** | 402 challenge → auto-pay → on-chain verification → resource delivery |
| **Policy DENY** | Blocked domain, disallowed chain, cumulative spend limit exceeded |
| **Payment Failed** | On-chain tx failure (insufficient funds, RPC error) |
| **Double Spend** | Same tx_hash rejected on second verification |
| **Require Approval** | Approval callback accept/deny/missing |
| **Expired Challenge** | Expired 402 challenge rejected before payment |

```bash
pytest tests/test_x402/test_agent_simulation.py -v
```

### Policy control

```python
from blockclaw.types import ChainId
from blockclaw.x402 import PaymentPolicy

policy = PaymentPolicy(
    max_auto_amount_usd=1.0,       # Auto-pay up to $1
    max_total_amount_usd=100.0,    # Cumulative spend limit
    allowed_chains={ChainId.ETHEREUM, ChainId.BASE},
    allowed_domains={"api.trusted.com"},
    blocked_domains={"evil.com"},
    allowed_tokens={"USDC", "USDT"},
)
```

## Tech Stack
- **Language**: Python 3.10+
- **LLM**: OpenAI SDK, Anthropic SDK, Google GenAI SDK
- **Blockchain**: solders (Solana), web3.py (Ethereum/Base), tronpy (Tron), JSON-RPC (Sui)
- **x402**: httpx (HTTP 402 protocol client)
- **Hardware**: hidapi (Ledger)
- **Core**: pydantic, pydantic-settings
- **Testing**: pytest, ruff

## Development

```bash
pip install -e ".[all,dev]"
pytest tests/ -v
ruff check blockclaw/
python scripts/test_devnet.py  # Solana Devnet integration test
```

---

**Status**: 5-chain real RPC (native balance + transfer + tx lookup) + Multi-LLM (5 providers) + x402 protocol (client + server on-chain verification + PriceFeed). Token swap/token balance queries are stubs  
**Next**: Jupiter DEX swap (Solana), SPL/ERC-20 token balance, Ledger APDU commands
