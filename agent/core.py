"""
BlockClaw - Updated Agent Core with Real Tools
Wallet, RPC, SolanaClient와 연동된 최종 Agent
"""
from typing import Literal
from langgraph.graph import StateGraph, END
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage
from pydantic import BaseModel

from wallet.manager import WalletManager
from onchain.solana_client import SolanaClient
from onchain.tools import get_balance, swap_token, create_wallet


class AgentState(BaseModel):
    messages: list[BaseMessage] = []
    wallet_address: str | None = None
    chain: Literal["solana", "base", "ethereum", "sui"] = "solana"
    last_action: str = ""
    memory_summary: str = ""


class BlockClawAgent:
    def __init__(self, wallet_type: str = "software"):
        self.wallet_manager = WalletManager(wallet_type=wallet_type)
        self.solana_client = SolanaClient(self.wallet_manager)
        self.tools = [get_balance, swap_token, create_wallet]
        self.graph = self._build_graph()
        
        print(f"🚀 BlockClaw Agent 시작됨 (Wallet: {wallet_type})")
        print(f"   지갑 주소: {self.wallet_manager.get_address()}")
    
    def _build_graph(self):
        workflow = StateGraph(AgentState)
        
        workflow.add_node("planner", self.planner_node)
        workflow.add_node("executor", self.executor_node)
        
        workflow.set_entry_point("planner")
        workflow.add_edge("planner", "executor")
        workflow.add_edge("executor", END)
        
        return workflow.compile()
    
    async def process(self, user_input: str) -> str:
        """메인 처리 함수"""
        state = AgentState(messages=[HumanMessage(content=user_input)])
        
        result = await self.graph.ainvoke(state)
        return result.messages[-1].content if result.messages else "작업 완료"
    
    async def planner_node(self, state: AgentState):
        """명령 분석 및 Tool 호출"""
        text = state.messages[-1].content.lower()
        
        if any(word in text for word in ["잔고", "balance", "얼마"]):
            result = get_balance.invoke({"chain": "solana"})
            state.messages.append(AIMessage(content=f"현재 잔고: {result}"))
            
        elif any(word in text for word in ["스왑", "swap", "교환"]):
            result = swap_token.invoke({"from_token": "SOL", "to_token": "USDC", "amount_usd": 10})
            state.messages.append(AIMessage(content=result))
            
        elif any(word in text for word in ["지갑", "wallet", "만들어", "create"]):
            result = create_wallet.invoke({"chain": "solana"})
            state.messages.append(AIMessage(content=result))
            
        else:
            state.messages.append(AIMessage(content="무엇을 도와드릴까요? (잔고, 스왑, 지갑 생성 등)"))
        
        return state
    
    async def executor_node(self, state: AgentState):
        """추가 실행 로직 (현재는 planner에서 대부분 처리)"""
        return state


print("✅ agent/core.py 최종 업데이트 완료")
print("   → Wallet + SolanaClient + Tools 완전 연동")
