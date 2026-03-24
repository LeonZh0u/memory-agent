"""Entry point for Discord relationship bot."""

import os
import sys
import asyncio
from dotenv import load_dotenv

from bot.llm import init_llm
from bot.agent import Agent
from bot.discord_adapter import DiscordAdapter, setup_commands


async def main():
    """Initialize and run the bot."""
    # Load environment variables
    load_dotenv()

    discord_token = os.getenv("DISCORD_TOKEN")
    owner_user_id = os.getenv("OWNER_USER_ID")
    llm_model = os.getenv("LLM_MODEL", "gpt-4o")

    # Validate required environment variables
    if not discord_token:
        print("ERROR: DISCORD_TOKEN not set in environment")
        sys.exit(1)
    if not owner_user_id:
        print("ERROR: OWNER_USER_ID not set in environment")
        sys.exit(1)

    try:
        owner_user_id = int(owner_user_id)
    except ValueError:
        print("ERROR: OWNER_USER_ID must be a valid integer")
        sys.exit(1)

    # Initialize LLM (OpenAI client)
    print(f"Initializing OpenAI LLM client with model: {llm_model}")
    init_llm(llm_model)

    # Initialize agent
    print("Initializing agent...")
    agent = Agent()
    await agent.initialize()

    # Initialize Discord bot
    print("Starting Discord bot...")
    bot = DiscordAdapter(owner_user_id=owner_user_id, agent=agent)

    # Setup commands
    setup_commands(bot)

    # Run bot
    try:
        await bot.start(discord_token)
    except KeyboardInterrupt:
        print("\nShutting down gracefully...")
        await bot.close()
    except Exception as e:
        print(f"Fatal error: {e}")
        await bot.close()
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
