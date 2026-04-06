"""
BlockClaw Wallet - Base Interface
Ledger 지원을 위한 Wallet 추상화 레이어
"""
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
from pathlib import Path


class BaseWallet(ABC):
    """모든 지갑이 구현해야 하는 추상 인터페이스"""
    
    @abstractmethod
    def get_address(self) -> str:
        """지갑 주소 반환"""
        pass
    
    @abstractmethod
    def sign_transaction(self, transaction: Any) -> bytes:
        """트랜잭션 서명 (Software / Ledger 공통)"""
        pass
    
    @abstractmethod
    def get_balance(self, token: str = "native") -> float:
        """잔고 조회"""
        pass
    
    @abstractmethod
    def is_hardware(self) -> bool:
        """하드웨어 월렛인지 여부"""
        pass


print("✅ wallet/base.py - Wallet 추상 인터페이스 로드 완료")
