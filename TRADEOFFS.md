# Top 5 Design Tradeoffs

## 1. File-Based Persistence vs Database

**Decision:** File-first (markdown + JSONL), no database

**Tradeoff:**
- ✅ **Pros:** Human-readable, easy inspection/debugging, no DB setup, version-controllable, simple backups
- ❌ **Cons:** No ACID guarantees, no concurrent writes (mitigated by turn lock), manual cleanup required, slower for large datasets

**Why:** For a single-owner bot, file simplicity beats DB complexity. Human readability was critical for debugging during development. The turn lock prevents concurrent writes anyway.

**Cost:** Would need refactor for multi-user or high-volume scenarios.

---

## 2. Lexical Memory Recall vs Vector Embeddings

**Decision:** Simple lexical overlap + tag matching for memory retrieval

**Tradeoff:**
- ✅ **Pros:** Zero embedding infrastructure, deterministic, debuggable, instant recall, no API costs
- ❌ **Cons:** Misses semantic similarity ("car" ≠ "vehicle"), requires exact tag matches, limited by vocabulary

**Why:** Kept it simple for MVP. Semantic search would require embedding API, vector DB, and added complexity. Current system works well enough for demo purposes.

**Cost:** Recall quality suffers for synonyms and conceptual connections.

---

## 3. Two-Pass LLM Pattern vs Single-Pass Structured Output

**Decision:** Separate calls for (1) chat response and (2) state update

**Tradeoff:**
- ✅ **Pros:** Cleaner separation of concerns, can use different temperatures, easier to debug/iterate, response quality not constrained by schema
- ❌ **Cons:** 2x LLM calls per turn, higher latency, higher cost, potential inconsistency between passes

**Why:** Conversational quality matters more than cost/latency for this use case. Structured output modes constrain creativity. The updater can be conservative independently.

**Cost:** Doubles inference cost and adds ~1-2s latency per turn.

---

## 4. Automatic Onboarding Completion vs Manual Signal

**Decision:** Auto-detect completion when `(bot_name + owner_name + owner_snapshot)` exist, confidence >= 0.5

**Tradeoff:**
- ✅ **Pros:** Never gets stuck in onboarding, no LLM errors, guaranteed transition, simple implementation
- ❌ **Cons:** Can't handle edge cases (owner refuses to share name), rigid criteria, may complete "too early" for complex setups

**Why:** Better to exit onboarding fast than get stuck in interrogation mode. The criteria are achievable in 2-4 turns naturally. Edge cases are rare for single-owner bot.

**Cost:** Sacrifices flexibility for reliability.

---

## 5. Conservative Identity Updates vs Reactive Personality

**Decision:** Traits require 3+ turns of evidence, voice evolves gradually, name freezes at confidence > 0.8

**Tradeoff:**
- ✅ **Pros:** Stable personality, no "identity churn", user can rely on consistent behavior, prevents wild LLM hallucinations
- ❌ **Cons:** Slow to adapt to major pivots, can feel "stuck" if owner wants to repurpose bot, less experimental/playful

**Why:** Trust requires consistency. A bot that reinvents itself every turn is frustrating. The original spec emphasized "gradual stabilization" over fluidity.

**Cost:** Harder to rapidly repurpose the bot for different roles (e.g., fitness coach → therapist).

---

## Honorable Mentions

**6. Heartbeat Evaluation via LLM vs Rule-Based**
- Chose LLM for flexibility and context-awareness
- Cost: Adds inference call per heartbeat evaluation (hourly)

**7. Open Loops in Relationship vs Separate Task System**
- Stored as simple list in relationship.md
- Simpler but no priority/deadline tracking

**8. No Avatar Generation**
- Skipped Phase 3 to focus on conversational core
- Would require separate image API integration

**9. Single Owner Binding**
- Hardcoded one-owner-only model
- Simpler auth but limits scalability

**10. Manual Memory Cleanup**
- No automatic expiry enforcement
- Would need background task for production
