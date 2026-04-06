# BlockClaw

**OpenClaw 스타일의 AI Blockchain Autonomous Agent**

AI가 자연어 명령을 통해 블록체인 위에서 자율적으로 행동할 수 있게 만드는 프레임워크입니다.

## 목표
- AI가 블록체인을 **인간처럼 쉽게** 사용할 수 있게 함
- OpenClaw처럼 직관적이고 확장 가능한 구조
- 멀티체인 지원 (Solana, Base, Ethereum 우선)
- 장기 메모리 + 목표 지향적 행동 + 자동 실행

## 핵심 컨셉
AI Agent가 "내 지갑 상태 알려줘", "지금 SOL 100달러만큼 USDC로 스왑해", "밈코인 트렌드 분석해서 30달러 투자해" 같은 명령을 자연어로 받고 실행합니다.

## 기술 스택
- **언어**: Python 3.11+
- **LLM**: Grok-4 또는 Claude 3.5 Sonnet
- **Agent Framework**: LangGraph (상태 머신 기반)
- **Blockchain**: web3.py, solana.py, Jupiter API
- **Vector Store**: ChromaDB (장기 메모리)
- **기타**: LangChain, pydantic, python-dotenv

## 프로젝트 구조
```
BlockClaw/
├── main.py                 # 메인 실행 파일
├── agent/
│   └── core.py             # AI Agent 핵심 (LangGraph)
├── wallet/
│   └── manager.py          # 지갑 생성, 관리, 서명
├── onchain/
│   ├── evm.py
│   ├── solana.py
│   └── jupiter.py
├── strategies/             # 트레이딩, 투자, 콘텐츠 전략
├── contracts/              # Solidity 스마트 컨트랙트
├── config/
│   └── settings.py
├── memory/                 # ChromaDB + JSON 메모리
├── requirements.txt
└── README.md
```

---

**현재 상태**: MVP 개발 단계  
**목표**: 빠르게 작동하는 PoC(PoC) → 점진적 고도화

**다음 단계**: 자연어 명령 → Tool Calling → 실제 블록체인 실행 파이프라인 구축
