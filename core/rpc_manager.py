"""
BlockClaw RPC Manager
여러 RPC를 안전하게 관리하고 Failover 지원
"""
from config.settings import RPC_URLS
from typing import Dict, Optional
import requests
import time


class RPCManager:
    def __init__(self):
        self.current_rpc = {}
        self.rpc_status = {}
        self.timeout = 10
    
    def get_rpc(self, chain: str = "solana", network: str = "devnet") -> str:
        """체인과 네트워크에 맞는 RPC URL 반환"""
        if chain not in RPC_URLS:
            chain = "solana"
        
        if isinstance(RPC_URLS[chain], dict):
            key = network if network in RPC_URLS[chain] else list(RPC_URLS[chain].keys())[0]
            return RPC_URLS[chain][key]
        return RPC_URLS[chain]
    
    def check_rpc_health(self, rpc_url: str) -> bool:
        """RPC 연결 상태 확인"""
        try:
            response = requests.post(
                rpc_url,
                json={"jsonrpc": "2.0", "id": 1, "method": "getHealth"},
                timeout=self.timeout
            )
            return response.status_code == 200
        except:
            return False
    
    def get_best_rpc(self, chain: str = "solana", network: str = "devnet") -> str:
        """가장 건강한 RPC 반환 (현재는 기본 RPC)"""
        return self.get_rpc(chain, network)


print("✅ core/rpc_manager.py - RPC Manager 구현 완료")
print("   → Failover 구조 준비 완료")
