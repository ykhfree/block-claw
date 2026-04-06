"""
BlockClaw Onchain Tools
AI Agent가 사용할 수 있는 블록체인 Tool 모음
"""
from langchain_core.tools import tool
from wallet.manager import WalletManager
from config.settings import DEFAULT_CHAIN

wallet_manager = WalletManager()
# wallet_manager.load()  # load 메서드가 임시로 추가됨

@tool
def get_balance(chain: str = None) -> str:
    """현재 지갑의 잔고를 조회합니다."""
    chain = chain or DEFAULT_CHAIN
    try:
        balance = wallet_manager.get_balance(chain)
        return f"{chain.upper()} 지갑 잔고: {balance}"
    except Exception as e:
        return f"잔고 조회 실패: {str(e)}"

@tool
def swap_token(from_token: str, to_token: str, amount_usd: float) -> str:
    """토큰을 스왑합니다. (Jupiter 또는 Uniswap 사용)"""
    return f"{amount_usd} USD相当의 {from_token}을 {to_token}로 스왑 요청됨 (실제 실행은 추후 구현)"

@tool
def create_wallet(chain: str = "solana") -> str:
    """새로운 지갑을 생성합니다."""
    address = wallet_manager.create_wallet(chain)
    return f"{chain.upper()} 지갑이 생성되었습니다.\n주소: {address}"

print("✅ onchain/tools.py Tool 로드 완료")
