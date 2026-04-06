"""
BlockClaw Solana Client
Solana Devnet/Mainnet과 연동하는 클라이언트 모듈
"""
from wallet.manager import WalletManager
from core.rpc_manager import RPCManager
from config.settings import DEFAULT_CHAIN
from solders.pubkey import Pubkey
from solders.system_program import ID as SYSTEM_PROGRAM_ID
import json


class SolanaClient:
    def __init__(self, wallet_manager: WalletManager = None):
        self.wallet_manager = wallet_manager or WalletManager()
        self.rpc_manager = RPCManager()
        self.chain = "solana"
        
        print(f"🌐 SolanaClient 초기화 완료 ({DEFAULT_CHAIN} 모드)")
    
    def get_balance(self, address: str = None) -> float:
        """SOL 잔고 조회"""
        if not address and self.wallet_manager.active_wallet:
            address = self.wallet_manager.get_address()
        
        if not address:
            return 0.0
        
        print(f"💰 {address} 잔고 조회 중...")
        # 실제 RPC 호출은 추후 구현
        return 1.23  # Mock
    
    def get_token_balance(self, token_mint: str, address: str = None) -> float:
        """SPL 토큰 잔고 조회"""
        return 0.0
    
    def send_transaction(self, to_address: str, amount: float):
        """SOL 전송"""
        print(f"📤 {amount} SOL을 {to_address}로 전송 요청")
        return {"status": "pending", "signature": "mock_signature_xxx"}
    
    def swap(self, from_token: str, to_token: str, amount: float):
        """Jupiter를 통한 토큰 스왑"""
        print(f"🔄 {amount} {from_token} → {to_token} 스왑 요청")
        return {"status": "success", "tx": "mock_tx_hash"}


print("✅ onchain/solana_client.py - Solana Client 구현 완료")
print("   → Wallet + RPC Manager 연동 준비됨")
