# BlockClaw

**OpenClaw 스타일의 AI Blockchain Autonomous Agent with Ledger Support**

AI가 자연어 명령을 통해 블록체인 작업을 안전하게 수행할 수 있는 프레임워크입니다.  
**Software Wallet**과 **Ledger 하드웨어 월렛**을 모두 지원합니다.

## 주요 특징
- 자연어 명령으로 블록체인 작업 수행
- Software Wallet + Ledger Hardware Wallet 지원
- Wallet Abstraction Layer 적용 (확장성 높음)
- LangGraph 기반 상태 관리 Agent
- Solana Devnet 중심 설계 (향후 멀티체인 확장 예정)

## 현재 구현된 기능

### Wallet 시스템
- `wallet/base.py` — 추상 Wallet 인터페이스
- `wallet/software.py` — Private Key 기반 Software Wallet
- `wallet/ledger.py` — Ledger 하드웨어 월렛 연동
- `wallet/manager.py` — Software/Ledger 통합 관리 (런타임 전환 가능)

### Core 시스템
- `agent/core.py` — LangGraph 기반 AI Agent (Tool Calling 연동)
- `core/rpc_manager.py` — RPC 연결 관리 및 Health Check
- `onchain/solana_client.py` — Solana 전용 클라이언트
- `onchain/tools.py` — LangChain Tool (`get_balance`, `swap_token`, `create_wallet`)

### 설정 및 실행
- `config/settings.py` — ENV 기반 안전한 설정
- `main.py` — Agent 실행 진입점
- `.env.example` — 환경 변수 템플릿

## 프로젝트 구조
```bash
BlockClaw/
├── main.py
├── agent/core.py
├── wallet/
│   ├── base.py
│   ├── software.py
│   ├── ledger.py
│   └── manager.py
├── core/rpc_manager.py
├── onchain/
│   ├── tools.py
│   └── solana_client.py
├── config/settings.py
├── PROJECT_STATUS.md
├── requirements.txt
└── README.md
```

## 기술 스택
- **언어**: Python 3.11+
- **Agent**: LangGraph + LangChain
- **Blockchain**: Solana (solders), Web3.py
- **Hardware**: hid (Ledger)
- **기타**: pydantic, python-dotenv

## 실행 방법
```bash
cd BlockClaw
python3 -m pip install -r requirements.txt
python3 main.py
```

---

**현재 상태**: MVP 기반 완성 (약 88%)
**다음 목표**: LLM 본격 연동 + 실제 RPC 호출 강화 + 장기 메모리 시스템

**작성일**: 2026년 4월 6일
