#!/usr/bin/env python3
"""Interactive testing script for the bot with automatic cleanup on exit."""

import os
import sys
import asyncio
import signal
from datetime import datetime
from dotenv import load_dotenv

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bot.llm import init_llm
from bot.agent import Agent


# Files to clean up on exit
DATA_FILES = [
    "data/identity.md",
    "data/relationship.md",
    "data/memories.jsonl",
    "data/recent.jsonl",
    "data/summary.md",
]


def cleanup_data_files():
    """Remove all persistent data files."""
    print("\n" + "=" * 60)
    print("CLEANING UP TEST DATA")
    print("=" * 60)
    for filepath in DATA_FILES:
        if os.path.exists(filepath):
            try:
                os.remove(filepath)
                print(f"✓ Removed {filepath}")
            except Exception as e:
                print(f"✗ Failed to remove {filepath}: {e}")
        else:
            print(f"- {filepath} (didn't exist)")
    print("=" * 60)


async def interactive_chat():
    """Run interactive chat session."""
    # Load environment variables
    load_dotenv()

    # Initialize LLM client
    llm_model = os.getenv("LLM_MODEL", "gpt-4o")
    print(f"Initializing OpenAI LLM client with model: {llm_model}")
    init_llm(llm_model)

    # Initialize agent
    agent = Agent()
    await agent.initialize()

    print("\n" + "=" * 60)
    print("INTERACTIVE CHAT SESSION")
    print("=" * 60)
    print("Type your messages and press Enter to chat.")
    print("Commands:")
    print("  !quit or !exit - Exit and clean up data")
    print("  !state - Show current identity and relationship")
    print("  !memories - Show recent memories")
    print("=" * 60)
    print()

    user_name = input("What's your name? ").strip() or "User"
    print(f"\nGreat! Chat as {user_name}.\n")

    turn_count = 0
    onboarding_was_complete = False

    # Agent speaks first - send initial greeting
    print("Initializing bot...\n")
    initial_greeting = await agent.handle_message(
        user_id=12345,
        user_name=user_name,
        content="[SYSTEM: Bot just activated. Greet the user naturally and start onboarding.]",
        timestamp=datetime.now(),
    )

    if initial_greeting:
        print(f"Bot: {initial_greeting}\n")
        turn_count += 1
    else:
        print("Bot: [Failed to initialize greeting]\n")

    while True:
        try:
            # Get user input
            user_input = input(f"{user_name}: ").strip()

            if not user_input:
                continue

            # Handle commands
            if user_input.lower() in ["!quit", "!exit"]:
                print("\nExiting chat session...")
                break

            if user_input == "!state":
                identity = await agent.get_identity()
                relationship = await agent.get_relationship()
                print(f"\n--- Identity State ---")
                print(f"Name: {identity.provisional_name or 'not chosen'} (confidence: {identity.name_confidence:.2f})")
                print(f"Stage: {identity.stage}")
                print(f"Traits: {', '.join(identity.traits) if identity.traits else 'none yet'}")
                print(f"\n--- Relationship State ---")
                print(f"Owner: {relationship.owner_name or 'unknown'}")
                print(f"Trust: {relationship.trust_level}")
                print(f"Ongoing topics: {', '.join(relationship.ongoing_topics[:3]) if relationship.ongoing_topics else 'none'}")
                print()
                continue

            if user_input == "!memories":
                memories = await agent.get_recent_memories(limit=10)
                print(f"\n--- Recent Memories (last 10) ---")
                if memories:
                    for i, mem in enumerate(memories, 1):
                        print(f"{i}. [{mem['kind']}] {mem['text']} (salience: {mem['salience']:.2f})")
                else:
                    print("No memories yet.")
                print()
                continue

            # Process message through agent
            turn_count += 1
            timestamp = datetime.now()

            response = await agent.handle_message(
                user_id=12345,
                user_name=user_name,
                content=user_input,
                timestamp=timestamp,
            )

            if response:
                print(f"\nBot: {response}\n")

                # Check if onboarding just completed
                relationship = await agent.get_relationship()
                if relationship.onboarding_complete and not onboarding_was_complete:
                    print("=" * 60)
                    print("✓ ONBOARDING COMPLETE - Bot is now in normal operation mode")
                    print("=" * 60)
                    print()
                    onboarding_was_complete = True
            else:
                print("\n[Bot failed to respond]\n")

        except KeyboardInterrupt:
            print("\n\nInterrupted! Exiting...")
            break
        except EOFError:
            print("\n\nEOF detected. Exiting...")
            break
        except Exception as e:
            print(f"\nError: {e}")
            import traceback
            traceback.print_exc()
            print()

    print(f"\nTotal turns: {turn_count}")


def main():
    """Main entry point with cleanup."""
    # Register cleanup on normal exit
    import atexit
    atexit.register(cleanup_data_files)

    # Register cleanup on SIGINT/SIGTERM
    def signal_handler(sig, frame):
        print("\n\nReceived signal, cleaning up...")
        cleanup_data_files()
        sys.exit(0)

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # Run interactive chat
    try:
        asyncio.run(interactive_chat())
    except Exception as e:
        print(f"Fatal error: {e}")
        import traceback
        traceback.print_exc()
    finally:
        # Cleanup will happen via atexit
        pass


if __name__ == "__main__":
    main()
