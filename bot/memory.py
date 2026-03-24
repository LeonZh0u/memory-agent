"""Selective memory operations - JSONL-based episodic storage."""

import os
import json
import aiofiles
from typing import List, Dict, Any, Optional, Set
from datetime import datetime, timedelta
from dataclasses import dataclass, asdict


DATA_DIR = "data"
MEMORIES_PATH = os.path.join(DATA_DIR, "memories.jsonl")


@dataclass
class Memory:
    """A single selective memory entry."""
    ts: str  # ISO timestamp
    kind: str  # preference, fact, event, routine, feedback, etc.
    text: str  # Human-readable memory text
    tags: List[str]  # For retrieval
    salience: float  # 0.0-1.0, how important/relevant
    follow_up_at: Optional[str] = None  # ISO timestamp for future follow-up
    expires_at: Optional[str] = None  # ISO timestamp for expiry

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dict for JSON serialization."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Memory":
        """Create from dict."""
        return cls(**data)

    def is_expired(self) -> bool:
        """Check if memory has expired."""
        if not self.expires_at:
            return False
        return datetime.fromisoformat(self.expires_at) < datetime.utcnow()

    def should_follow_up(self) -> bool:
        """Check if it's time for follow-up."""
        if not self.follow_up_at:
            return False
        return datetime.fromisoformat(self.follow_up_at) <= datetime.utcnow()


async def load_memories() -> List[Memory]:
    """Load all non-expired memories from disk."""
    if not os.path.exists(MEMORIES_PATH):
        return []

    memories = []
    try:
        async with aiofiles.open(MEMORIES_PATH, "r", encoding="utf-8") as f:
            async for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    mem = Memory.from_dict(data)
                    if not mem.is_expired():
                        memories.append(mem)
                except json.JSONDecodeError as e:
                    print(f"Error decoding memory line: {e}")
                    continue
    except Exception as e:
        print(f"Error loading memories: {e}")
        return []

    return memories


async def save_memory(memory: Memory) -> None:
    """Append a single memory to the JSONL file."""
    os.makedirs(DATA_DIR, exist_ok=True)

    try:
        async with aiofiles.open(MEMORIES_PATH, "a", encoding="utf-8") as f:
            await f.write(json.dumps(memory.to_dict()) + "\n")
    except Exception as e:
        print(f"Error saving memory: {e}")


async def save_memories_batch(memories: List[Memory]) -> None:
    """Save multiple memories at once."""
    os.makedirs(DATA_DIR, exist_ok=True)

    try:
        async with aiofiles.open(MEMORIES_PATH, "a", encoding="utf-8") as f:
            for mem in memories:
                await f.write(json.dumps(mem.to_dict()) + "\n")
    except Exception as e:
        print(f"Error saving memories batch: {e}")


async def compact_memories() -> None:
    """
    Rewrite memories file, removing expired entries.
    Call this periodically to prevent unbounded growth.
    """
    memories = await load_memories()

    if not memories:
        return

    # Rewrite file with only non-expired memories
    try:
        async with aiofiles.open(MEMORIES_PATH, "w", encoding="utf-8") as f:
            for mem in memories:
                await f.write(json.dumps(mem.to_dict()) + "\n")
        print(f"Compacted memories: {len(memories)} entries retained")
    except Exception as e:
        print(f"Error compacting memories: {e}")


def recall_memories(
    memories: List[Memory],
    query: str = "",
    tags: Optional[List[str]] = None,
    limit: int = 5,
) -> List[Memory]:
    """
    Retrieve relevant memories based on query and tags.
    Simple scoring: lexical overlap + tag match + salience + recency.
    """
    if not memories:
        return []

    query_words = set(query.lower().split()) if query else set()
    query_tags = set(tags or [])

    scored = []
    for mem in memories:
        score = 0.0

        # Lexical overlap
        mem_words = set(mem.text.lower().split())
        if query_words:
            overlap = len(query_words & mem_words)
            score += overlap * 0.3

        # Tag match
        mem_tags = set(mem.tags)
        if query_tags:
            tag_overlap = len(query_tags & mem_tags)
            score += tag_overlap * 0.4

        # Salience
        score += mem.salience * 0.2

        # Recency (newer is better)
        try:
            mem_time = datetime.fromisoformat(mem.ts)
            age_hours = (datetime.utcnow() - mem_time).total_seconds() / 3600
            recency_score = 1.0 / (1.0 + age_hours / 24.0)  # Decay over days
            score += recency_score * 0.1
        except:
            pass

        scored.append((score, mem))

    # Sort by score descending
    scored.sort(key=lambda x: x[0], reverse=True)

    return [mem for score, mem in scored[:limit]]


async def get_open_loops() -> List[Memory]:
    """Get memories with follow-up times that are due."""
    memories = await load_memories()
    return [mem for mem in memories if mem.should_follow_up()]


async def get_recent_memories(limit: int = 10) -> List[Memory]:
    """Get most recent memories."""
    memories = await load_memories()

    # Sort by timestamp descending
    memories.sort(key=lambda m: m.ts, reverse=True)

    return memories[:limit]
