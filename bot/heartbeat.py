"""Heartbeat-driven proactive outreach system with file-backed outbox."""

import os
import json
import asyncio
import aiofiles
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List
from bot.state import Identity, Relationship, load_identity, load_relationship
from bot.memory import load_memories, recall_memories
from bot.llm import get_llm


OUTBOX_PATH = "data/outbox.jsonl"


async def evaluate_heartbeat(
    identity: Identity,
    relationship: Relationship,
) -> Optional[Dict[str, Any]]:
    """
    Evaluate whether to send a proactive message.

    Returns:
        Dict with message and reasoning, or None if no message should be sent.
    """
    # Only send proactive messages after onboarding is complete
    if not relationship.onboarding_complete:
        return None

    # Check if we're in cooldown period
    if relationship.cooldown_until:
        cooldown_time = datetime.fromisoformat(relationship.cooldown_until)
        if datetime.utcnow() < cooldown_time:
            print(f"In cooldown until {relationship.cooldown_until}")
            return None

    # Check if too many ignored messages
    if relationship.ignored_proactive_count >= 3:
        print(f"Too many ignored messages ({relationship.ignored_proactive_count}), backing off")
        return None

    # Check time since last owner reply
    if not relationship.last_owner_reply_at:
        return None

    last_reply = datetime.fromisoformat(relationship.last_owner_reply_at)
    time_since_reply = datetime.utcnow() - last_reply

    # Don't message if they just replied recently (< 4 hours)
    if time_since_reply < timedelta(hours=4):
        return None

    # Load memories and open loops
    memories = await load_memories()

    # Build context for heartbeat evaluation
    evaluation_prompt = _build_heartbeat_prompt(
        identity,
        relationship,
        time_since_reply,
        memories,
    )

    llm = get_llm()
    messages = [
        {"role": "system", "content": evaluation_prompt},
        {"role": "user", "content": "Evaluate now and return your decision in JSON format."},
    ]

    # Get structured evaluation
    result = await llm.structured(
        messages,
        response_format={"type": "json_object"},
        temperature=0.5,
    )

    if not result:
        print("Heartbeat: LLM failed to evaluate")
        return None

    should_send = result.get("should_send_message", False)
    reasoning = result.get("reasoning", "")
    message = result.get("message", "")

    if should_send and message:
        return {
            "message": message,
            "reasoning": reasoning,
        }

    return None


def _build_heartbeat_prompt(
    identity: Identity,
    relationship: Relationship,
    time_since_reply: timedelta,
    memories: list,
) -> str:
    """Build prompt for heartbeat evaluation."""

    # Format open loops
    open_loops_text = ""
    if relationship.open_loops:
        open_loops_text = "\n".join([f"- {loop}" for loop in relationship.open_loops[:5]])
    else:
        open_loops_text = "None"

    # Get recent relevant memories
    relevant_memories = recall_memories(memories, query="", tags=[], limit=5)
    memories_text = ""
    if relevant_memories:
        memories_text = "\n".join([f"- [{m.kind}] {m.text}" for m in relevant_memories])
    else:
        memories_text = "None"

    hours_since_reply = int(time_since_reply.total_seconds() / 3600)

    return f"""You are evaluating whether to send a proactive message to the owner.

Your Identity:
Name: {identity.provisional_name}
Voice: {identity.voice or "Not yet defined"}

Relationship Context:
Owner: {relationship.owner_name}
Trust level: {relationship.trust_level}
Hours since last reply: {hours_since_reply}
Ignored proactive count: {relationship.ignored_proactive_count}

Owner Snapshot:
{relationship.owner_snapshot or "No snapshot yet"}

Open Loops (things to follow up on):
{open_loops_text}

Recent Memories:
{memories_text}

Evaluation Guidelines:
- ONLY send a message if there's a STRONG reason (open loop to check in on, meaningful update to share, time-sensitive follow-up)
- DO NOT send generic "just checking in" messages
- Consider the trust level (stranger = almost never, close = more appropriate)
- Consider time since last reply (4-12 hours = rare, 12-24 hours = occasional, 24+ hours = more acceptable)
- If ignored_proactive_count > 0, be MORE selective
- The message should feel natural and motivated, not forced

Response format (JSON):
{{
  "should_send_message": true or false,
  "reasoning": "Clear explanation of why or why not to send a message (be specific about which open loop or context motivated this)",
  "message": "The actual message to send (only if should_send_message is true, otherwise empty string)"
}}

Be conservative. It's better to say nothing than to be annoying."""


async def start_heartbeat_loop(bot, interval_seconds: int = 3600):
    """
    Start the heartbeat loop that periodically evaluates proactive outreach.

    Args:
        bot: Discord bot instance
        interval_seconds: How often to check (default 1 hour)
    """
    print(f"Starting heartbeat loop (interval: {interval_seconds}s)")

    # Start delivery loop as background task
    asyncio.create_task(_delivery_loop(bot))

    while True:
        try:
            await asyncio.sleep(interval_seconds)

            # Load current state
            identity = await load_identity()
            relationship = await load_relationship()

            # Evaluate heartbeat
            result = await evaluate_heartbeat(identity, relationship)

            if result:
                # Queue message in outbox
                await queue_proactive_message(
                    message=result["message"],
                    reasoning=result["reasoning"],
                )
                print(f"Heartbeat: Queued proactive message - {result['reasoning']}")
            else:
                print("Heartbeat: No proactive message needed")

        except Exception as e:
            print(f"Heartbeat loop error: {e}")
            import traceback
            traceback.print_exc()


async def _delivery_loop(bot):
    """
    Deliver pending proactive messages and track ignores.
    Checks every 5 minutes.
    """
    print("Starting delivery loop...")

    while True:
        try:
            await asyncio.sleep(300)  # Check every 5 minutes

            pending = await get_pending_messages()

            for entry in pending:
                timestamp = entry.get("timestamp")
                message = entry.get("message")

                if not timestamp or not message:
                    continue

                # Try to deliver
                success = await bot.send_to_owner(message)

                if success:
                    # Mark as delivered and note when
                    await mark_message_delivered(timestamp)
                    # Store timestamp for ignore tracking
                    await _track_sent_message(timestamp)
                    print(f"Delivered proactive message from {timestamp}")
                else:
                    print(f"Failed to deliver message from {timestamp}")

            # Check for ignored messages (sent >12 hours ago with no reply)
            await _check_for_ignores()

        except Exception as e:
            print(f"Delivery loop error: {e}")
            import traceback
            traceback.print_exc()


async def _track_sent_message(timestamp: str):
    """Track a sent proactive message for ignore detection."""
    os.makedirs("data", exist_ok=True)

    entry = {
        "sent_at": timestamp,
        "checked": False,
    }

    try:
        async with aiofiles.open("data/sent_proactive.jsonl", "a", encoding="utf-8") as f:
            await f.write(json.dumps(entry) + "\n")
    except Exception as e:
        print(f"Error tracking sent message: {e}")


async def _check_for_ignores():
    """Check if any sent messages were ignored (no reply after 12 hours)."""
    sent_path = "data/sent_proactive.jsonl"
    if not os.path.exists(sent_path):
        return

    from bot.state import load_relationship, save_relationship

    relationship = await load_relationship()
    now = datetime.utcnow()
    updated_entries = []
    found_ignore = False

    try:
        async with aiofiles.open(sent_path, "r", encoding="utf-8") as f:
            async for line in f:
                line = line.strip()
                if not line:
                    continue

                try:
                    entry = json.loads(line)

                    # Skip already checked
                    if entry.get("checked"):
                        updated_entries.append(entry)
                        continue

                    sent_at = datetime.fromisoformat(entry["sent_at"])
                    time_since_sent = now - sent_at

                    # If >12 hours and no reply since then, consider ignored
                    if time_since_sent > timedelta(hours=12):
                        last_reply = relationship.last_owner_reply_at

                        # If no reply or reply was before message was sent
                        if not last_reply or datetime.fromisoformat(last_reply) < sent_at:
                            found_ignore = True
                            entry["checked"] = True
                            print(f"Detected ignored proactive message from {entry['sent_at']}")
                        else:
                            # They replied, mark as checked
                            entry["checked"] = True

                    updated_entries.append(entry)

                except (json.JSONDecodeError, ValueError):
                    continue

        # Rewrite tracking file
        if updated_entries:
            async with aiofiles.open(sent_path, "w", encoding="utf-8") as f:
                for entry in updated_entries:
                    await f.write(json.dumps(entry) + "\n")

        # Handle ignore
        if found_ignore:
            relationship.ignored_proactive_count += 1

            # Set escalating cooldown
            if relationship.ignored_proactive_count == 1:
                cooldown_hours = 24
            elif relationship.ignored_proactive_count == 2:
                cooldown_hours = 48
            else:
                cooldown_hours = 72

            cooldown_until = now + timedelta(hours=cooldown_hours)
            relationship.cooldown_until = cooldown_until.isoformat()

            await save_relationship(relationship)
            print(f"Ignore detected. Count: {relationship.ignored_proactive_count}, cooldown until {relationship.cooldown_until}")

    except Exception as e:
        print(f"Error checking for ignores: {e}")


# Outbox functions (file-backed message queue)

async def queue_proactive_message(message: str, reasoning: str) -> None:
    """Queue a proactive message in the outbox."""
    os.makedirs("data", exist_ok=True)

    entry = {
        "timestamp": datetime.utcnow().isoformat(),
        "message": message,
        "reasoning": reasoning,
        "delivered": False,
    }

    try:
        async with aiofiles.open(OUTBOX_PATH, "a", encoding="utf-8") as f:
            await f.write(json.dumps(entry) + "\n")
        print(f"Queued proactive message: {reasoning}")
    except Exception as e:
        print(f"Error queuing message: {e}")


async def get_pending_messages() -> List[Dict[str, Any]]:
    """Get all pending (undelivered) messages from the outbox."""
    if not os.path.exists(OUTBOX_PATH):
        return []

    pending = []
    try:
        async with aiofiles.open(OUTBOX_PATH, "r", encoding="utf-8") as f:
            async for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                    if not entry.get("delivered", False):
                        pending.append(entry)
                except json.JSONDecodeError:
                    continue
    except Exception as e:
        print(f"Error reading outbox: {e}")
        return []

    return pending


async def mark_message_delivered(timestamp: str) -> None:
    """Mark a message as delivered by rewriting the outbox."""
    if not os.path.exists(OUTBOX_PATH):
        return

    # Read all entries
    entries = []
    try:
        async with aiofiles.open(OUTBOX_PATH, "r", encoding="utf-8") as f:
            async for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                    if entry.get("timestamp") == timestamp:
                        entry["delivered"] = True
                        entry["delivered_at"] = datetime.utcnow().isoformat()
                    entries.append(entry)
                except json.JSONDecodeError:
                    continue
    except Exception as e:
        print(f"Error reading outbox for update: {e}")
        return

    # Rewrite outbox
    try:
        async with aiofiles.open(OUTBOX_PATH, "w", encoding="utf-8") as f:
            for entry in entries:
                await f.write(json.dumps(entry) + "\n")
        print(f"Marked message delivered: {timestamp}")
    except Exception as e:
        print(f"Error updating outbox: {e}")
