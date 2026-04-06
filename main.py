# BlockClaw - AI Blockchain Agent
# Main entry point

import asyncio

from blockclaw.agent.core import BlockClawAgent


async def main():
    agent = BlockClawAgent(chains=["solana"])
    print("BlockClaw Agent has started.")
    print(f"Model: {agent._config.llm_model}")
    print("Enter a natural language command. (exit to quit)\n")

    while True:
        try:
            user_input = input("You: ")
            if user_input.lower() in ["exit", "quit"]:
                print("Shutting down BlockClaw.")
                break

            response = await agent.process(user_input)
            print(f"BlockClaw: {response}\n")

        except KeyboardInterrupt:
            print("\nShutting down BlockClaw.")
            break
        except Exception as e:
            print(f"Error occurred: {e}")


if __name__ == "__main__":
    asyncio.run(main())
