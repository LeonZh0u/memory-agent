"""Core agent turn pipeline."""

import asyncio
from datetime import datetime
from typing import Optional, List, Dict, Any
from bot.state import (
    Identity, Relationship,
    load_identity, save_identity,
    load_relationship, save_relationship,
)
from bot.llm import get_llm
from bot.prompts import build_chat_context, compact_recent_turns
from bot.updater import update_state_after_turn
from bot.memory import save_memories_batch, get_recent_memories, Memory


class Agent:
    """Main conversational agent with turn lock and state management."""

    def __init__(self):
        self.turn_lock = asyncio.Lock()
        self.identity: Optional[Identity] = None
        self.relationship: Optional[Relationship] = None
        self.turn_count: int = 0

    async def initialize(self):
        """Load state from disk."""
        self.identity = await load_identity()
        self.relationship = await load_relationship()
        print(f"Agent initialized - Stage: {self.identity.stage}, Trust: {self.relationship.trust_level}")

    async def handle_message(
        self,
        user_id: int,
        user_name: str,
        content: str,
        timestamp: datetime,
    ) -> Optional[str]:
        """
        Main turn pipeline for handling user messages.
        Returns response text or None on failure.
        """
        async with self.turn_lock:
            try:
                # Reload state to ensure freshness
                self.identity = await load_identity()
                self.relationship = await load_relationship()
                self.turn_count += 1

                # Build prompt context with memory recall
                messages = await build_chat_context(
                    self.identity,
                    self.relationship,
                    user_name,
                    content,
                )

                # Generate conversational response
                llm = get_llm()
                response = await llm.chat(messages, temperature=0.8)

                if not response:
                    return self._fallback_response()

                # Save recent turn
                await self._save_recent_turn(user_name, content, response, timestamp)
                
                # Post-turn state update
                updated_identity, updated_relationship, new_memories = await update_state_after_turn(
                    self.identity,
                    self.relationship,
                    user_name,
                    content,
                    response,
                    self.turn_count,
                )

                # Update timestamps
                updated_relationship.last_owner_reply_at = timestamp.isoformat()
                updated_relationship.ignored_proactive_count = 0  # Reset on any reply

                # Save updated state
                self.identity = updated_identity
                self.relationship = updated_relationship
                await save_identity(self.identity)
                await save_relationship(self.relationship)

                # Save new memories
                if new_memories:
                    await save_memories_batch(new_memories)
                    print(f"Saved {len(new_memories)} new memories")

                # Periodic compaction (every 25 turns)
                if self.turn_count % 25 == 0:
                    await compact_recent_turns(max_turns=20)

                return response

            except Exception as e:
                print(f"Error in handle_message: {e}")
                import traceback
                traceback.print_exc()
                return self._fallback_response()


    def _fallback_response(self) -> str:
        """Graceful fallback when LLM fails."""
        fallbacks = [
            "I'm having trouble gathering my thoughts right now. Could you say that again?",
            "Sorry, my mind wandered for a moment there. What were you saying?",
            "I seem to be having a moment of confusion. Can we try that again?",
        ]
        import random
        return random.choice(fallbacks)

    async def _save_recent_turn(
        self,
        user_name: str,
        user_message: str,
        bot_response: str,
        timestamp: datetime,
    ):
        """Save turn to recent.jsonl (simplified for Phase 1)."""
        import json
        import aiofiles
        import os

        turn = {
            "timestamp": timestamp.isoformat(),
            "user": user_name,
            "user_message": user_message,
            "bot_response": bot_response,
        }

        path = "data/recent.jsonl"
        os.makedirs("data", exist_ok=True)

        try:
            async with aiofiles.open(path, "a", encoding="utf-8") as f:
                await f.write(json.dumps(turn) + "\n")
        except Exception as e:
            print(f"Error saving recent turn: {e}")

    # Methods for discord commands
    async def get_identity(self) -> Identity:
        """Get current identity state."""
        if not self.identity:
            self.identity = await load_identity()
        return self.identity

    async def get_relationship(self) -> Relationship:
        """Get current relationship state."""
        if not self.relationship:
            self.relationship = await load_relationship()
        return self.relationship

    async def save_relationship(self, relationship: Relationship):
        """Save updated relationship."""
        self.relationship = relationship
        await save_relationship(relationship)

    async def get_recent_memories(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Get recent memories."""
        memories = await get_recent_memories(limit)
        return [mem.to_dict() for mem in memories]

    async def start_heartbeat(self, bot):
        """Start heartbeat loop."""
        from bot.heartbeat import start_heartbeat_loop
        import os

        interval = int(os.getenv("HEARTBEAT_INTERVAL", "3600"))
        asyncio.create_task(start_heartbeat_loop(bot, interval))

    async def evaluate_heartbeat(self):
        """Manually evaluate heartbeat now (for debugging)."""
        from bot.heartbeat import evaluate_heartbeat, queue_proactive_message

        # Load fresh state
        identity = await load_identity()
        relationship = await load_relationship()

        result = await evaluate_heartbeat(identity, relationship)

        if result:
            await queue_proactive_message(
                message=result["message"],
                reasoning=result["reasoning"],
            )
            return result
        return None

