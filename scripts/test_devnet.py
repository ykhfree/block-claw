"""
Solana Devnet integration test script.
Tests: airdrop → balance check → SOL transfer → balance check

Usage:
    python scripts/test_devnet.py
"""
import asyncio

from blockclaw.tools.toolkit import BlockClawToolkit
from blockclaw.types import ChainId
from blockclaw.wallet.software import SoftwareWallet


async def main():
    toolkit = BlockClawToolkit(chains=["solana"])
    addr = toolkit.wallet_manager.get_address(ChainId.SOLANA)

    print("=" * 50)
    print("BlockClaw — Solana Devnet Integration Test")
    print("=" * 50)
    print(f"Wallet: {addr}")
    print()

    # Step 1: Initial balance
    print("[1/5] Checking initial balance...")
    result = await toolkit.execute("blockclaw_get_balance", chain="solana")
    print(f"  → {result}")
    print()

    # Step 2: Airdrop
    print("[2/5] Requesting 1 SOL airdrop...")
    result = await toolkit.execute("blockclaw_airdrop", chain="solana", amount=1.0)
    print(f"  → {result}")
    print()

    # Step 3: Balance after airdrop
    print("[3/5] Checking balance after airdrop...")
    result = await toolkit.execute("blockclaw_get_balance", chain="solana")
    print(f"  → {result}")
    print()

    # Step 4: Send 0.1 SOL to a new wallet
    receiver = SoftwareWallet(chain=ChainId.SOLANA)
    print(f"[4/5] Sending 0.1 SOL to {receiver.get_address()}...")
    result = await toolkit.execute(
        "blockclaw_send_transaction",
        chain="solana",
        to=receiver.get_address(),
        amount=0.1,
    )
    print(f"  → {result}")
    print()

    # Step 5: Final balance
    print("[5/5] Checking final balance...")
    result = await toolkit.execute("blockclaw_get_balance", chain="solana")
    print(f"  → {result}")
    print()

    print("=" * 50)
    print("Done!")


if __name__ == "__main__":
    asyncio.run(main())
