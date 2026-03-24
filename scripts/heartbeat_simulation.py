#!/usr/bin/env python3
"""Simulation demonstrating heartbeat-driven proactive outreach."""

import os
import sys
import asyncio
from datetime import datetime, timedelta
from dotenv import load_dotenv

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bot.llm import init_llm
from bot.agent import Agent
from bot.state import save_identity, save_relationship, Identity, Relationship
from bot.memory import save_memories_batch, Memory
from bot.heartbeat import evaluate_heartbeat
from bot.heartbeat import get_pending_messages


async def setup_scenario():
    """Set up a realistic scenario for heartbeat evaluation."""

    # Create identity for a fitness coach bot
    identity = Identity(
        provisional_name="BigBoi",
        name_confidence=0.9,
        voice="Direct, motivating, and no-nonsense. I push hard but care deeply about results.",
        traits=["Motivational", "Accountable", "Results-driven", "Intense"],
        self_story="I'm a hardcore fitness coach designed to push Leon to his limits and keep him accountable on his 8-week HIIT program.",
        stage="exploring",
    )

    # Create relationship with owner - onboarding complete, has open loops
    relationship = Relationship(
        owner_name="Leon",
        owner_snapshot="Leon is 180lbs at 5'11'', a skier who wants to improve athletic performance. He's in an 8-week HIIT program focused on strength and stamina. Currently in Week 1, baseline phase.",
        preferences=["Hardcore fitness coaching", "HIIT training", "Athletic performance"],
        routines=["8-week HIIT program", "Week 1 baseline workouts"],
        ongoing_topics=["8-week HIIT program", "Week 1 workouts", "Athletic performance for skiing"],
        open_loops=[
            "Schedule first training session for Week 1",
            "Check in on Week 1 Day 1 completion",
            "Follow up on how the baseline workout went",
        ],
        interaction_preferences="Wants to be pushed hard with accountability throughout the program.",
        trust_level="acquaintance",
        last_owner_reply_at=(datetime.utcnow() - timedelta(hours=18)).isoformat(),
        ignored_proactive_count=0,
        cooldown_until=None,
        onboarding_complete=True,
    )

    # Create some relevant memories
    memories = [
        Memory(
            ts=datetime.utcnow().isoformat(),
            kind="preference",
            text="Leon wants an 8-week HIIT program focused on athletic performance for skiing.",
            tags=["fitness", "HIIT", "skiing", "program"],
            salience=0.9,
        ),
        Memory(
            ts=datetime.utcnow().isoformat(),
            kind="fact",
            text="Leon is 180lbs at 5'11''.",
            tags=["physical_stats"],
            salience=0.7,
        ),
        Memory(
            ts=datetime.utcnow().isoformat(),
            kind="event",
            text="Proposed Week 1 workout plan: 3-4 days/week focusing on form and baseline.",
            tags=["workout", "week1", "planning"],
            salience=0.8,
        ),
        Memory(
            ts=datetime.utcnow().isoformat(),
            kind="feedback",
            text="Leon confirmed ready to start Week 1 workouts.",
            tags=["confirmation", "week1"],
            salience=0.8,
        ),
    ]

    # Save everything
    await save_identity(identity)
    await save_relationship(relationship)
    await save_memories_batch(memories)

    print("=" * 60)
    print("SCENARIO SETUP COMPLETE")
    print("=" * 60)
    print(f"Bot: {identity.provisional_name}")
    print(f"Owner: {relationship.owner_name}")
    print(f"Hours since last reply: {18}")
    print(f"Open loops: {len(relationship.open_loops)}")
    print(f"Onboarding complete: {relationship.onboarding_complete}")
    print("=" * 60)
    print()


async def run_simulation():
    """Run heartbeat simulation."""
    # Load environment variables
    load_dotenv()

    # Initialize LLM
    llm_model = os.getenv("LLM_MODEL", "gpt-4o")
    print(f"Initializing LLM client: {llm_model}\n")
    init_llm(llm_model)

    # Set up scenario
    await setup_scenario()

    # Load state
    agent = Agent()
    await agent.initialize()

    print("HEARTBEAT EVALUATION")
    print("=" * 60)
    print("Evaluating whether to send proactive message...\n")

    # Evaluate heartbeat
    result = await agent.evaluate_heartbeat()

    if result:
        print("✓ DECISION: Send proactive message\n")
        print(f"REASONING:")
        print(f"{result['reasoning']}\n")
        print(f"MESSAGE:")
        print(f"{result['message']}\n")

        # Check outbox
        pending = await get_pending_messages()
        print("=" * 60)
        print(f"OUTBOX STATUS: {len(pending)} pending message(s)")
        print("=" * 60)

        if pending:
            for msg in pending:
                print(f"\nQueued at: {msg['timestamp']}")
                print(f"Reasoning: {msg['reasoning']}")
                print(f"Message: {msg['message'][:200]}...")

    else:
        print("✗ DECISION: No proactive message needed\n")
        print("Heartbeat determined that conditions are not right for outreach.")

    print("\n" + "=" * 60)
    print("SIMULATION COMPLETE")
    print("=" * 60)


async def cleanup():
    """Clean up simulation data."""
    import os

    files = [
        "data/identity.md",
        "data/relationship.md",
        "data/memories.jsonl",
        "data/recent.jsonl",
        "data/outbox.jsonl",
    ]

    print("\nCleaning up simulation data...")
    for f in files:
        if os.path.exists(f):
            os.remove(f)
            print(f"✓ Removed {f}")


if __name__ == "__main__":
    try:
        asyncio.run(run_simulation())
    finally:
        asyncio.run(cleanup())
