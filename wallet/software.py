"""
BlockClaw - Software Wallet Implementation
소프트웨어 기반 지갑 (Private Key 사용)
"""
from wallet.base import BaseWallet
from typing import Any, Optional
import json
from pathlib import Path
from config.settings import TEST_WALLET_PATH, USE_TEST_WALLET


class SoftwareWallet(BaseWallet):
    def __init__(self, private_key: str = None, chain: str = "solana"):
        self.chain = chain
        self.private_key = private_key
        self.address = None
        self._load_or_create()
    
    def _load_or_create(self):
        """지갑 로드 또는 생성"""
        if self.private_key:
            # Private Key가 주어진 경우
            if self.chain == "solana":
                from solders.keypair import Keypair
                kp = Keypair.from_base58_string(self.private_key)
                self.address = str(kp.pubkey())
            else:
                # EVM 계열
                from eth_account import Account
                acct = Account.from_key(self.private_key)
                self.address = acct.address
        else:
            # 테스트 지갑 생성
            self._create_test_wallet()
    
    def _create_test_wallet(self):
        """테스트용 지갑 생성"""
        if self.chain == "solana":
            from solders.keypair import Keypair
            kp = Keypair()
            self.private_key = kp.secret().hex()
            self.address = str(kp.pubkey())
        else:
            from eth_account import Account
            acct = Account.create()
            self.private_key = acct.key.hex()
            self.address = acct.address
    
    def get_address(self) -> str:
        return self.address
    
    def sign_transaction(self, transaction: Any) -> bytes:
        """트랜잭션 서명 (실제 구현은 체인별로 다름)"""
        raise NotImplementedError("체인별 서명 구현 필요")
    
    def get_balance(self, token: str = "native") -> float:
        """잔고 조회 (나중에 RPC Manager와 연동)"""
        return 0.0  # 임시
    
    def is_hardware(self) -> bool:
        return False
    
    def export_private_key(self) -> str:
        """Private Key 내보내기 (주의: 보안에 유의)"""
        return self.private_key


print("✅ wallet/software.py - Software Wallet 구현 완료")
