"""Post-turn structured state updater."""

import json
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta

from bot.llm import get_llm
from bot.state import Identity, Relationship
from bot.memory import Memory, save_memories_batch


async def update_state_after_turn(
    identity: Identity,
    relationship: Relationship,
    user_name: str,
    user_message: str,
    bot_response: str,
    conversation_turn_count: int,
) -> tuple[Identity, Relationship, List[Memory]]:
    """
    Post-turn structured update pass.

    Returns updated (identity, relationship, new_memories).
    """
    llm = get_llm()

    # Build update prompt
    update_prompt = _build_update_prompt(
        identity, relationship, user_name, user_message, bot_response, conversation_turn_count
    )

    messages = [
        {"role": "system", "content": update_prompt},
        {"role": "user", "content": f"User: {user_message}\nBot: {bot_response}"},
    ]

    # Request structured JSON response with strict schema validation
    result = await llm.structured(messages, response_format={"type": "json_object"}, temperature=0.3)

    if not result:
        print("Updater: LLM failed, returning unchanged state")
        return identity, relationship, []

    # Apply patches
    identity = _apply_identity_patch(identity, result.get("identity_patch", {}))
    relationship = _apply_relationship_patch(relationship, result.get("relationship_patch", {}))

    # Auto-detect onboarding completion based on hard criteria
    if not relationship.onboarding_complete:
        if _check_onboarding_complete(identity, relationship):
            print("Auto-detecting onboarding complete")
            relationship.onboarding_complete = True

    # Create memories
    new_memories = _create_memories(result.get("memory_candidates", []))

    return identity, relationship, new_memories


def _check_onboarding_complete(identity: Identity, relationship: Relationship) -> bool:
    """
    Automatically check if onboarding essentials are satisfied.

    Criteria (ALL must be true):
    - Bot has a name (provisional_name is not empty)
    - Bot's name has reasonable confidence (>= 0.5)
    - Owner's name is known (owner_name is not empty)
    - Basic owner context exists (owner_snapshot is not empty)

    These checks ensure the bot has enough info to operate normally.
    """
    has_bot_name = bool(identity.provisional_name and identity.provisional_name.strip())
    has_name_confidence = identity.name_confidence >= 0.5
    has_owner_name = bool(relationship.owner_name and relationship.owner_name.strip())
    has_owner_context = bool(relationship.owner_snapshot and relationship.owner_snapshot.strip())

    return has_bot_name and has_name_confidence and has_owner_name and has_owner_context


def _build_update_prompt(
    identity: Identity,
    relationship: Relationship,
    user_name: str,
    user_message: str,
    bot_response: str,
    turn_count: int,
) -> str:
    """Build the updater system prompt."""
    return f"""You are a post-conversation state updater. After each turn, you analyze what changed and update persistent state.

Current turn count: {turn_count}

Current Identity:
{identity.to_markdown()}

Current Relationship:
{relationship.to_markdown()}

Your task:
1. Analyze the conversation turn
2. Determine what should be updated in identity and relationship
3. Extract selective memories worth keeping
4. Identify open loops for future follow-up

CRITICAL: Identity vs Relationship
- Identity.provisional_name = THE BOT'S NAME (not the owner's name!)
- Relationship.owner_name = THE USER'S NAME (currently: {user_name})
- NEVER set identity.provisional_name to the owner's name
- If the owner suggests a name for the bot, update identity.provisional_name
- If the owner introduces themselves, update relationship.owner_name

ONBOARDING STATUS:
Current: {"COMPLETE" if relationship.onboarding_complete else "IN PROGRESS"}
Note: Onboarding auto-completes when bot has name + owner name is known.
You don't need to manually set onboarding_complete - it's automatic.

Response format (JSON):
{{
  "identity_patch": {{
    "provisional_name": "string or null",
    "name_confidence": 0.0-1.0 or null,
    "voice": "string or null",
    "traits": ["trait1", "trait2"] or null,
    "self_story": "string or null",
    "visual_motifs": ["motif1"] or null,
    "stage": "awakening|exploring|stabilizing|established" or null
  }},
  "relationship_patch": {{
    "owner_name": "string or null",
    "owner_snapshot": "string or null",
    "preferences": ["pref1", "pref2"] or null,
    "routines": ["routine1"] or null,
    "ongoing_topics": ["topic1"] or null,
    "open_loops": ["loop1"] or null,
    "interaction_preferences": "string or null",
    "trust_level": "stranger|acquaintance|friend|close" or null,
    "active_hours_guess": "string or null"
  }},
  "memory_candidates": [
    {{
      "kind": "preference|fact|event|routine|feedback",
      "text": "human-readable memory",
      "tags": ["tag1", "tag2"],
      "salience": 0.0-1.0,
      "follow_up_at": "ISO timestamp or null",
      "expires_at": "ISO timestamp or null"
    }}
  ]
}}

Guidelines:
- ONLY include fields that actually changed (use null for unchanged)
- For list fields, provide COMPLETE new list ONLY if substantive changes needed; otherwise use null
- Be extremely conservative with identity changes - identity should stabilize, not churn
- Traits should only change after 3+ turns of consistent evidence
- Voice should evolve gradually, not rewrite every turn
- Name should only change when there's explicit confirmation from owner
- Once name_confidence > 0.8, freeze the name permanently
- Stage progression: awakening (0-5 turns) -> exploring (6-15) -> stabilizing (16-30) -> established (31+)
- Trust level evolves based on depth of sharing over time
- Be selective with memories - only store genuinely useful information
- Memory text should be concise and retrievable
- Open loops are things to follow up on later (events, promises, ongoing topics)
- Salience: 0.1-0.3 (low), 0.4-0.6 (medium), 0.7-1.0 (high)
- In awakening/early exploring stages, identity can shift more
- In stabilizing/established stages, identity should be very stable - only refine, don't rewrite

Return only valid JSON."""


def _apply_identity_patch(identity: Identity, patch: Dict[str, Any]) -> Identity:
    """Apply patch to identity, creating a new instance."""
    updates = {}

    if patch.get("provisional_name") is not None:
        updates["provisional_name"] = patch["provisional_name"]

    if patch.get("name_confidence") is not None:
        updates["name_confidence"] = float(patch["name_confidence"])

    if patch.get("voice") is not None:
        updates["voice"] = patch["voice"]

    if patch.get("traits") is not None:
        updates["traits"] = patch["traits"]

    if patch.get("self_story") is not None:
        updates["self_story"] = patch["self_story"]

    if patch.get("visual_motifs") is not None:
        updates["visual_motifs"] = patch["visual_motifs"]

    if patch.get("stage") is not None:
        updates["stage"] = patch["stage"]

    # Create new identity with updates
    return Identity(
        provisional_name=updates.get("provisional_name", identity.provisional_name),
        name_confidence=updates.get("name_confidence", identity.name_confidence),
        voice=updates.get("voice", identity.voice),
        traits=updates.get("traits", identity.traits),
        self_story=updates.get("self_story", identity.self_story),
        visual_motifs=updates.get("visual_motifs", identity.visual_motifs),
        avatar_prompt=identity.avatar_prompt,  # Not updated here
        avatar_generated=identity.avatar_generated,
        stage=updates.get("stage", identity.stage),
    )


def _apply_relationship_patch(relationship: Relationship, patch: Dict[str, Any]) -> Relationship:
    """Apply patch to relationship, creating a new instance."""
    updates = {}

    if patch.get("owner_name") is not None:
        updates["owner_name"] = patch["owner_name"]

    if patch.get("owner_snapshot") is not None:
        updates["owner_snapshot"] = patch["owner_snapshot"]

    if patch.get("preferences") is not None:
        updates["preferences"] = patch["preferences"]

    if patch.get("routines") is not None:
        updates["routines"] = patch["routines"]

    if patch.get("ongoing_topics") is not None:
        updates["ongoing_topics"] = patch["ongoing_topics"]

    if patch.get("open_loops") is not None:
        updates["open_loops"] = patch["open_loops"]

    if patch.get("interaction_preferences") is not None:
        updates["interaction_preferences"] = patch["interaction_preferences"]

    if patch.get("trust_level") is not None:
        updates["trust_level"] = patch["trust_level"]

    if patch.get("active_hours_guess") is not None:
        updates["active_hours_guess"] = patch["active_hours_guess"]

    if patch.get("onboarding_complete") is not None:
        updates["onboarding_complete"] = patch["onboarding_complete"]

    return Relationship(
        owner_name=updates.get("owner_name", relationship.owner_name),
        owner_snapshot=updates.get("owner_snapshot", relationship.owner_snapshot),
        preferences=updates.get("preferences", relationship.preferences),
        routines=updates.get("routines", relationship.routines),
        ongoing_topics=updates.get("ongoing_topics", relationship.ongoing_topics),
        open_loops=updates.get("open_loops", relationship.open_loops),
        interaction_preferences=updates.get("interaction_preferences", relationship.interaction_preferences),
        trust_level=updates.get("trust_level", relationship.trust_level),
        last_owner_reply_at=relationship.last_owner_reply_at,
        ignored_proactive_count=relationship.ignored_proactive_count,
        cooldown_until=relationship.cooldown_until,
        active_hours_guess=updates.get("active_hours_guess", relationship.active_hours_guess),
        onboarding_complete=updates.get("onboarding_complete", relationship.onboarding_complete),
    )


def _create_memories(candidates: List[Dict[str, Any]]) -> List[Memory]:
    """Convert memory candidates to Memory objects."""
    memories = []
    now = datetime.utcnow()

    for candidate in candidates:
        try:
            mem = Memory(
                ts=now.isoformat(),
                kind=candidate.get("kind", "fact"),
                text=candidate.get("text", ""),
                tags=candidate.get("tags", []),
                salience=float(candidate.get("salience", 0.5)),
                follow_up_at=candidate.get("follow_up_at"),
                expires_at=candidate.get("expires_at"),
            )
            memories.append(mem)
        except Exception as e:
            print(f"Error creating memory: {e}")
            continue

    return memories
