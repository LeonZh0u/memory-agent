# Memory Agent

A proactive agent with personality that develops its own identity through conversation and maintains a persistent relationship with its owner. Includes a production-ready Discord implementation, but the core agent is channel-agnostic.

## What It Does

**Starts knowing nothing** → Gradually becomes someone through conversation → Remembers what matters → Reaches out when appropriate

### Core Features

🎭 **Identity Development**
- Wakes up blank, discovers personality through conversation
- Persistent state: name, voice, traits, self-story (`data/identity.md`)
- Stage progression: awakening → exploring → stabilizing → established

🤝 **Relationship Management**
- Learns owner name, preferences, routines, interaction style
- Tracks open loops (things to follow up on later)
- Trust levels evolve: stranger → acquaintance → friend → close

🧠 **Selective Memory**
- Episodic memory, not full transcripts (preferences, facts, events, routines)
- Smart recall: top 3-5 relevant memories per turn
- Salience scoring + tag-based retrieval

🚀 **Smart Onboarding**
- Distinct modes: onboarding (2-4 turns) vs normal operation
- Auto-completes when bot has name + owner context
- Answer-first pattern: responds before asking (max 1 question/turn)

💓 **Motivated Proactive Outreach**
- Hourly heartbeat evaluation (only reaches out for strong reasons)
- Ignore/backoff logic: escalating cooldowns (24h → 48h → 72h)
- File-backed outbox survives restarts

## Quick Start

```bash
# 1. Install
pip install -r requirements.txt

# 2. Configure
cp .env.example .env
# Edit .env with Discord token, owner ID, LLM credentials

# 3. Test interactively
python3 scripts/interactive_test.py  # Auto-cleanup on exit

# 4. Test heartbeat
python3 scripts/heartbeat_simulation.py  # Shows proactive message reasoning

# 5. Run Discord bot
python3 -m bot.main
```

## Architecture

```
bot/
├── agent.py         # Core orchestration, turn lock
├── state.py         # Identity/Relationship persistence
├── memory.py        # Selective episodic storage + recall
├── prompts.py       # Context assembly, summary compaction
├── updater.py       # Post-turn structured updates
├── heartbeat.py     # Proactive outreach + file-backed outbox
├── llm.py           # OpenAI client wrapper
├── discord_adapter.py  # Events, owner binding, debug commands
└── main.py          # Entry point

data/
├── identity.md      # Bot's evolving identity (YAML + markdown)
├── relationship.md  # Owner relationship state
├── memories.jsonl   # Selective memories
├── recent.jsonl     # Last 10 turns
├── summary.md       # Compacted older history
└── outbox.jsonl     # Queued proactive messages
```

**Key Pattern:** Two-pass LLM
1. Generate conversational response
2. Structured JSON state update (conservative patches)

## Debug Commands (Discord)

Owner-only commands in Discord (requires `OWNER_USER_ID` match):

- `!state` - Show identity and relationship
- `!memories` - Show recent memories
- `!heartbeat` - Trigger evaluation with reasoning
- `!reset_cooldown` - Clear backoff

**Note**: The core agent is channel-agnostic. Discord is the reference implementation.

## Configuration

`.env` variables:
- `DISCORD_TOKEN` - Bot token
- `OWNER_USER_ID` - Discord user ID
- `LLM_MODEL` - Model name (default: `gpt-4o`)
- `OPENAI_API_KEY` - OpenAI API key
- `HEARTBEAT_INTERVAL` - Seconds between checks (default: 3600)

## Design Principles

1. **File-first** - Human-readable markdown + JSONL, no database
2. **Graceful degradation** - Every LLM call has fallbacks
3. **Conservative by default** - Better silent than annoying
4. **Answer-first** - Respond before asking
5. **Motivated outreach** - Only reach out for real reasons
6. **Identity stability** - Evolves gradually, not rewritten

## What's NOT Included

- ❌ Avatar generation (stub only)
- ❌ Multi-owner support
- ❌ Advanced retrieval (vector search)
- ❌ Voice/audio

## License

MIT
