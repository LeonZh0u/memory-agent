# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

This is a proactive agent with personality that develops its own identity through conversation and maintains a persistent relationship with a single owner. It starts knowing nothing and gradually becomes "someone" through interaction, with selective memory and motivated proactive outreach.

**Channel-agnostic core**: The agent architecture (bot/agent.py, bot/state.py, bot/memory.py) is independent of any messaging platform. Discord (bot/discord_adapter.py) is the reference implementation, but you could create adapters for Slack, CLI, web chat, etc.

## Commands

### Testing & Development
```bash
# Interactive testing (auto-cleanup on exit)
python3 scripts/interactive_test.py

# Test heartbeat/proactive message logic
python3 scripts/heartbeat_simulation.py

# Run the agent (Discord implementation)
python3 -m bot.main
```

### Setup
```bash
# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env with:
# - DISCORD_TOKEN (bot token)
# - OWNER_USER_ID (Discord user ID)
# - LLM_MODEL (default: gpt-4o)
# - OPENAI_API_KEY (OpenAI API key)
# - HEARTBEAT_INTERVAL (seconds, default: 3600)
```

## Architecture

### Core Pattern: Two-Pass LLM
Every conversational turn has two LLM calls:
1. **Chat response** (bot/prompts.py) - Generate conversational reply
2. **State update** (bot/updater.py) - Structured JSON patch for identity/relationship/memories

This separation allows conversational quality without being constrained by JSON schemas.

### Turn Pipeline (bot/agent.py)
The `Agent` class orchestrates each turn with a turn lock:
1. Reload state (identity, relationship) from disk
2. Build chat context with memory recall (bot/prompts.py)
3. Generate conversational response via LLM
4. Save turn to recent.jsonl
5. Call updater for structured state patches
6. Apply patches to identity/relationship
7. Save new memories
8. Periodic compaction (every 25 turns)

### State Management (bot/state.py)
Two core dataclasses with markdown+YAML persistence:

**Identity** (data/identity.md):
- Bot's name (provisional_name, name_confidence)
- Voice, traits, self-story, visual motifs
- Stage progression: awakening → exploring → stabilizing → established
- Conservative updates: traits require 3+ turns evidence, name freezes at confidence > 0.8

**Relationship** (data/relationship.md):
- Owner name, snapshot, preferences, routines
- Ongoing topics, open loops (follow-up items)
- Trust level: stranger → acquaintance → friend → close
- Proactive outreach metadata (ignored count, cooldown)
- Onboarding status (auto-completes when bot has name + owner context)

### Memory System (bot/memory.py)
JSONL-based episodic storage (data/memories.jsonl):
- Selective memories: preferences, facts, events, routines, feedback
- Each memory has: text, tags, salience (0.0-1.0), optional expiry/follow-up
- Recall uses lexical overlap + tag match + salience + recency scoring
- Top 3-5 memories injected into each turn's context
- Manual compaction needed (no automatic expiry enforcement)

### Context Assembly (bot/prompts.py)
Messages built in this order:
1. System scaffold (onboarding mode vs normal operation mode)
2. Identity context (name, voice, traits, self-story)
3. Relationship context (owner info, preferences, ongoing topics)
4. Recalled memories (top 5 relevant to current message)
5. Summary of older history (from data/summary.md)
6. Recent conversation turns (last 10 from data/recent.jsonl)
7. Current user message

**Onboarding mode**: Answer-first pattern, max 1 question/turn, complete in 2-4 turns
**Normal mode**: Respond before asking, often zero questions, gradual identity stabilization

### Proactive Outreach (bot/heartbeat.py)
Hourly evaluation (configurable via HEARTBEAT_INTERVAL):
- Only after onboarding complete
- Checks cooldown period and ignored count
- Requires strong motivation (open loops, meaningful updates)
- Conservative by default: trust level and time-since-reply matter
- LLM evaluates context and returns JSON: should_send_message, reasoning, message
- File-backed outbox (data/outbox.jsonl) survives restarts
- Ignore/backoff logic: 24h → 48h → 72h escalating cooldowns

### Data Files
All stored in `data/` directory:
- **identity.md**: Bot's evolving identity (YAML frontmatter + markdown sections)
- **relationship.md**: Owner relationship state (YAML frontmatter + markdown)
- **memories.jsonl**: Selective episodic memories (append-only, manual compaction)
- **recent.jsonl**: Last N conversation turns (auto-compacted every 25 turns)
- **summary.md**: Compacted older history (appended when recent.jsonl grows too large)
- **outbox.jsonl**: Queued proactive messages with delivery status

### LLM Integration (bot/llm.py)
OpenAI client wrapper:
- `chat()`: Conversational responses (temperature=0.8)
- `structured()`: JSON-formatted responses (temperature=0.3)
- `image()`: DALL-E image generation
- Fallback handling for all calls

### Channel Adapters
**Discord** (bot/discord_adapter.py):
- Owner-only debug commands (requires OWNER_USER_ID match):
  - `!state` - Show identity and relationship
  - `!memories` - Show recent memories
  - `!heartbeat` - Trigger evaluation with reasoning
  - `!reset_cooldown` - Clear backoff
- Event handlers for message routing to core agent

**Note**: The core agent is platform-independent. You can create adapters for other channels (Slack, CLI, web chat, etc.) by implementing similar event routing.

## Design Principles

1. **File-first persistence**: Human-readable markdown + JSONL, no database
2. **Graceful degradation**: Every LLM call has fallbacks
3. **Conservative by default**: Better silent than annoying (especially for proactive messages)
4. **Answer-first conversation**: Respond before asking, max 1 question/turn
5. **Motivated outreach**: Only reach out for real reasons (open loops, meaningful updates)
6. **Identity stability**: Evolves gradually in early stages, freezes in later stages
7. **Automatic onboarding completion**: Hard criteria (bot name + owner context) trigger exit from onboarding

## Key Tradeoffs (see TRADEOFFS.md)

- File-based persistence vs database (chose files for simplicity/readability)
- Lexical memory recall vs vector embeddings (chose lexical for zero infrastructure)
- Two-pass LLM vs single-pass structured output (chose two-pass for quality)
- Auto onboarding completion vs manual signal (chose auto with hard criteria)
- Conservative identity updates vs reactive personality (chose conservative for stability)

## Important Notes

- **Single-owner only**: Hardcoded to one OWNER_USER_ID
- **Turn lock**: Prevents concurrent writes (mitigates file-based race conditions)
- **No avatar generation**: Stub only, Phase 3 not implemented
- **Manual memory cleanup**: No automatic expiry enforcement (would need background task)
- **Onboarding auto-completes**: When bot has name (confidence >= 0.5) + owner name + owner snapshot
- **Name vs owner name confusion**: Identity.provisional_name is the BOT's name, Relationship.owner_name is the USER's name (updater has specific guardrails for this)
