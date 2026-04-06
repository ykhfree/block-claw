# BlockClaw - AI Blockchain Agent
# 메인 실행 파일

from agent.core import BlockClawAgent
import asyncio

async def main():
    agent = BlockClawAgent()
    print("🦾 BlockClaw Agent가 시작되었습니다.")
    print("자연어 명령을 입력하세요. (종료: exit)\n")
    
    while True:
        try:
            user_input = input("You: ")
            if user_input.lower() in ['exit', 'quit', '종료']:
                print("BlockClaw를 종료합니다.")
                break
                
            response = await agent.process(user_input)
            print(f"BlockClaw: {response}\n")
            
        except KeyboardInterrupt:
            print("\nBlockClaw를 종료합니다.")
            break
        except Exception as e:
            print(f"오류 발생: {e}")

if __name__ == "__main__":
    asyncio.run(main())
