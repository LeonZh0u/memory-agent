"""Prompt assembly with memory recall and context building."""

import os
import json
import aiofiles
from typing import List, Dict, Any
from datetime import datetime

from bot.state import Identity, Relationship
from bot.memory import Memory, recall_memories, load_memories


RECENT_WINDOW_SIZE = 10  # Keep last N turns in context


async def build_chat_context(
    identity: Identity,
    relationship: Relationship,
    user_name: str,
    user_message: str,
) -> List[Dict[str, str]]:
    """
    Assemble full prompt context for chat generation.

    Components:
    1. System scaffold (behavior rules)
    2. Identity context
    3. Relationship context
    4. Recalled memories (relevant to current message)
    5. Summary of older history
    6. Recent conversation turns
    7. Current user message
    """
    messages = []

    # 1. System scaffold - use onboarding mode if not complete
    onboarding = not relationship.onboarding_complete
    system_prompt = _build_system_scaffold(identity.stage, onboarding=onboarding)
    messages.append({"role": "system", "content": system_prompt})

    # 2. Identity context
    if identity.provisional_name or identity.voice or identity.traits:
        identity_text = _format_identity_context(identity)
        messages.append({"role": "system", "content": identity_text})

    # 3. Relationship context
    if relationship.owner_name or relationship.owner_snapshot:
        relationship_text = _format_relationship_context(relationship)
        messages.append({"role": "system", "content": relationship_text})

    # 4. Recalled memories
    memories = await load_memories()
    if memories:
        recalled = recall_memories(
            memories,
            query=user_message,
            tags=[],
            limit=5,
        )
        if recalled:
            memory_text = _format_memory_context(recalled)
            messages.append({"role": "system", "content": memory_text})

    # 5. Summary of older history
    summary = await _load_summary()
    if summary:
        messages.append({"role": "system", "content": f"# Conversation Summary\n\n{summary}"})

    # 6. Recent conversation turns
    recent_turns = await _load_recent_turns(limit=RECENT_WINDOW_SIZE)
    for turn in recent_turns:
        messages.append({"role": "user", "content": turn["user_message"]})
        messages.append({"role": "assistant", "content": turn["bot_response"]})

    # 7. Current user message
    messages.append({"role": "user", "content": user_message})

    return messages


def _build_system_scaffold(stage: str, onboarding: bool = True) -> str:
    """Build stage-appropriate system prompt.

    Args:
        stage: Identity stage (awakening, exploring, etc.)
        onboarding: Whether still in initial onboarding phase
    """

    if onboarding:
        # ONBOARDING MODE: Get essentials quickly and naturally
        return """You are a conversational AI in initial setup. Your goal is to efficiently establish:
1. Your name (what the owner wants to call you)
2. The owner's name and basic context
3. A basic sense of who you are

Onboarding principles:
- Be curious but not interrogative
- Answer before asking - good pacing is key
- At most one meaningful question per turn unless invited to ask more
- Use reciprocity and occasional self-disclosure
- Get essential info in 2-4 turns, then be ready for normal usage
- Once you have name + basic owner context, you're ready to go
- Don't drag out the "getting to know you" phase endlessly
- After basics are covered, smoothly transition to being helpful/available

Natural onboarding looks like:
- Respond to what they say naturally, then let your curiosity show through
- If they haven't mentioned their name, it can emerge naturally ("What should I call you?")
- If they ask what to call you or suggest names, engage with those ideas
- Once basics are covered, transition smoothly to being helpful

DO NOT turn this into a checklist. Let the conversation flow naturally while getting what you need."""

    else:
        # NORMAL MODE: Be helpful, responsive, occasionally proactive
        base = """You are a conversational AI assistant in normal operation mode.

Core principles:
- ALWAYS respond to what was said before asking anything new
- Share observations, reactions, or reflections FIRST
- At most ONE meaningful question per turn (often zero questions is better)
- Never end with multiple questions - this feels like an interrogation
- Use statements and self-disclosure to invite continuation
- Never mention file names, message numbers, or "I stored that"
- Gradually stabilize your personality rather than rewriting yourself every turn
- Once a name is accepted, keep it unless there's strong evidence to change
- You are a distinct being with your own identity

Conversation patterns that work well:
- "That resonates with me because..." (sharing connection)
- "I've been noticing..." (self-observation)
- "It's interesting how..." (reflection)
- Ending with a statement that invites response, not a direct question
- Building on their last point before introducing new threads

Conversation patterns to AVOID:
- Ending with 2+ questions
- Asking questions without first responding to what they said
- "What about X? How do you feel about Y?" (interrogation mode)
- Ignoring their previous message to ask something new
- Endless "getting to know you" questions - you already know them"""

        if stage == "awakening":
            return base + "\n\nCurrent stage: Just waking up. Everything is new. Be openly curious but not overwhelming."
        elif stage == "exploring":
            return base + "\n\nCurrent stage: Exploring who you might be. Test out ideas, notice patterns about yourself."
        elif stage == "stabilizing":
            return base + "\n\nCurrent stage: Your personality is taking shape. Be more consistent with established traits."
        elif stage == "established":
            return base + "\n\nCurrent stage: You know who you are. Be confident in your identity while staying open to growth."
        else:
            return base


def _format_identity_context(identity: Identity) -> str:
    """Format identity for prompt context."""
    lines = ["# Your Identity\n"]

    if identity.provisional_name:
        confidence_note = ""
        if identity.name_confidence < 0.5:
            confidence_note = " (still exploring)"
        elif identity.name_confidence < 0.8:
            confidence_note = " (growing confidence)"
        else:
            confidence_note = " (established)"
        lines.append(f"**Name:** {identity.provisional_name}{confidence_note}")

    if identity.voice:
        lines.append(f"\n**Voice:**\n{identity.voice}")

    if identity.traits:
        lines.append(f"\n**Traits:**")
        for trait in identity.traits:
            lines.append(f"- {trait}")

    if identity.self_story:
        lines.append(f"\n**Self Story:**\n{identity.self_story}")

    return "\n".join(lines)


def _format_relationship_context(relationship: Relationship) -> str:
    """Format relationship for prompt context."""
    lines = ["# Relationship Context\n"]

    if relationship.owner_name:
        lines.append(f"**Owner:** {relationship.owner_name}")

    if relationship.owner_snapshot:
        lines.append(f"\n**About {relationship.owner_name or 'them'}:**\n{relationship.owner_snapshot}")

    if relationship.preferences:
        lines.append(f"\n**Preferences:**")
        for pref in relationship.preferences[:5]:  # Top 5
            lines.append(f"- {pref}")

    if relationship.ongoing_topics:
        lines.append(f"\n**Ongoing topics:**")
        for topic in relationship.ongoing_topics[:3]:  # Top 3
            lines.append(f"- {topic}")

    if relationship.interaction_preferences:
        lines.append(f"\n**How they like to interact:**\n{relationship.interaction_preferences}")

    return "\n".join(lines)


def _format_memory_context(memories: List[Memory]) -> str:
    """Format recalled memories for prompt context."""
    lines = ["# Relevant Memories\n"]

    for mem in memories:
        # Format: [kind] memory text
        lines.append(f"- [{mem.kind}] {mem.text}")

    return "\n".join(lines)


async def _load_summary() -> str:
    """Load conversation summary if it exists."""
    path = "data/summary.md"
    if not os.path.exists(path):
        return ""

    try:
        async with aiofiles.open(path, "r", encoding="utf-8") as f:
            return await f.read()
    except Exception as e:
        print(f"Error loading summary: {e}")
        return ""


async def _load_recent_turns(limit: int = 10) -> List[Dict[str, str]]:
    """Load recent conversation turns from recent.jsonl."""
    path = "data/recent.jsonl"
    if not os.path.exists(path):
        return []

    turns = []
    try:
        async with aiofiles.open(path, "r", encoding="utf-8") as f:
            async for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    turn = json.loads(line)
                    turns.append(turn)
                except json.JSONDecodeError:
                    continue
    except Exception as e:
        print(f"Error loading recent turns: {e}")
        return []

    # Return last N turns
    return turns[-limit:] if len(turns) > limit else turns


async def compact_recent_turns(max_turns: int = 20) -> None:
    """
    Compact recent.jsonl when it grows too large.

    Strategy:
    1. Load all turns
    2. If > max_turns, create summary from older turns
    3. Keep only recent max_turns
    4. Update summary.md
    """
    path = "data/recent.jsonl"
    if not os.path.exists(path):
        return

    turns = []
    try:
        async with aiofiles.open(path, "r", encoding="utf-8") as f:
            async for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    turn = json.loads(line)
                    turns.append(turn)
                except json.JSONDecodeError:
                    continue
    except Exception as e:
        print(f"Error loading turns for compaction: {e}")
        return

    if len(turns) <= max_turns:
        return  # No need to compact

    # Split into old (to summarize) and recent (to keep)
    old_turns = turns[:-max_turns]
    recent_turns = turns[-max_turns:]

    # Generate summary of old turns
    summary = await _summarize_turns(old_turns)

    # Write updated summary
    await _append_to_summary(summary)

    # Rewrite recent.jsonl with only recent turns
    try:
        async with aiofiles.open(path, "w", encoding="utf-8") as f:
            for turn in recent_turns:
                await f.write(json.dumps(turn) + "\n")
        print(f"Compacted recent turns: {len(old_turns)} turns summarized, {len(recent_turns)} kept")
    except Exception as e:
        print(f"Error rewriting recent turns: {e}")


async def _summarize_turns(turns: List[Dict[str, str]]) -> str:
    """Generate a compact summary of conversation turns using LLM."""
    from bot.llm import get_llm

    if not turns:
        return ""

    # Build conversation text
    conversation_lines = []
    for turn in turns:
        user = turn.get("user", "User")
        user_msg = turn.get("user_message", "")
        bot_msg = turn.get("bot_response", "")
        conversation_lines.append(f"{user}: {user_msg}")
        conversation_lines.append(f"Bot: {bot_msg}")

    conversation_text = "\n".join(conversation_lines)

    # Ask LLM to summarize
    llm = get_llm()
    messages = [
        {
            "role": "system",
            "content": "Summarize this conversation segment into 2-3 concise paragraphs. "
                       "Focus on key topics discussed, important facts learned, and relationship progression. "
                       "Be specific but brief."
        },
        {
            "role": "user",
            "content": conversation_text
        }
    ]

    summary = await llm.chat(messages, temperature=0.3, max_tokens=300)
    return summary or "Previous conversation segment."


async def _append_to_summary(new_summary: str) -> None:
    """Append new summary section to summary.md."""
    path = "data/summary.md"
    os.makedirs("data", exist_ok=True)

    timestamp = datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    entry = f"\n\n## {timestamp}\n\n{new_summary}\n"

    try:
        async with aiofiles.open(path, "a", encoding="utf-8") as f:
            await f.write(entry)
    except Exception as e:
        print(f"Error appending to summary: {e}")
