"""
BlockClaw Wallet Manager - Unified Manager
Software Wallet과 Ledger Wallet을 통합 관리
"""
from wallet.base import BaseWallet
from wallet.software import SoftwareWallet
from wallet.ledger import LedgerWallet
from config.settings import USE_TEST_WALLET
from typing import Dict, Optional


class WalletManager:
    def __init__(self, wallet_type: str = "software", chain: str = "solana"):
        self.chain = chain
        self.wallet_type = wallet_type
        self.wallets: Dict[str, BaseWallet] = {}
        self.active_wallet: Optional[BaseWallet] = None
        
        self._initialize_wallet()
    
    def _initialize_wallet(self):
        """지갑 타입에 따라 초기화"""
        if self.wallet_type == "ledger":
            self.active_wallet = LedgerWallet(chain=self.chain)
            print(f"🔐 Ledger Wallet 모드로 초기화 ({self.chain})")
        else:
            self.active_wallet = SoftwareWallet(chain=self.chain)
            print(f"🔑 Software Wallet 모드로 초기화 ({self.chain})")
        
        if self.active_wallet:
            self.wallets[self.chain] = self.active_wallet
    
    def get_address(self) -> str:
        return self.active_wallet.get_address() if self.active_wallet else None
    
    def sign_transaction(self, tx: Any):
        return self.active_wallet.sign_transaction(tx)
    
    def get_balance(self, token: str = "native"):
        return self.active_wallet.get_balance(token)
    
    def is_hardware(self) -> bool:
        return self.active_wallet.is_hardware() if self.active_wallet else False
    
    def switch_wallet(self, wallet_type: str):
        """Software ↔ Ledger 전환"""
        self.wallet_type = wallet_type
        self._initialize_wallet()
        print(f"지갑 타입을 {wallet_type}로 전환했습니다.")
    
    def get_wallet_info(self) -> dict:
        return {
            "type": "ledger" if self.is_hardware() else "software",
            "chain": self.chain,
            "address": self.get_address(),
            "is_hardware": self.is_hardware()
        }

    def load(self):
        """저장된 지갑 정보를 로드 (현재는 구현 안됨)"""
        pass


print("✅ wallet/manager.py - 통합 Wallet Manager 리팩토링 완료")
print("   → Software + Ledger Wallet 지원")
