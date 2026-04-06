from dotenv import load_dotenv
import os
from pathlib import Path
from typing import Dict

load_dotenv()

# ======================
# 기본 설정
# ======================
ENV = os.getenv("ENV", "development")  # development, test, production

DEFAULT_CHAIN = "solana"
SUPPORTED_CHAINS = ["solana", "base", "ethereum", "sui"]

# ======================
# RPC 설정 (안전한 구조)
# ======================
RPC_URLS: Dict[str, str] = {
    "solana": {
        "devnet": os.getenv("SOLANA_DEVNET_RPC", "https://api.devnet.solana.com"),
        "mainnet": os.getenv("SOLANA_MAINNET_RPC", "https://api.mainnet-beta.solana.com")
    },
    "base": {
        "testnet": os.getenv("BASE_SEPOLIA_RPC", "https://sepolia.base.org"),
        "mainnet": os.getenv("BASE_MAINNET_RPC", "https://mainnet.base.org")
    }
}

# ======================
# LLM 설정
# ======================
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "grok")
LLM_MODEL = os.getenv("LLM_MODEL", "grok-4")

# ======================
# Wallet & Security
# ======================
USE_TEST_WALLET = ENV != "production"
TEST_WALLET_PATH = Path("config/test_wallets.json")

print(f"✅ config/settings.py 로드 완료 (ENV: {ENV})")
