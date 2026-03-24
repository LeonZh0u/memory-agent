"""State management for identity and relationship files."""

import os
from dataclasses import dataclass, field, asdict
from datetime import datetime
from typing import Optional, List
import yaml
import aiofiles


DATA_DIR = "data"


def _parse_markdown_sections(body: str, section_config: dict) -> dict:
    """
    Generic markdown section parser.

    Args:
        body: Markdown body text
        section_config: Dict mapping section headers to (field_name, is_list)
            e.g., {"## Voice": ("voice", False), "## Traits": ("traits", True)}

    Returns:
        Dict of parsed fields
    """
    parsed = {}
    current_section = None
    current_content = []

    for line in body.split("\n"):
        # Check if this line starts a known section
        matched_section = None
        for header, (field_name, is_list) in section_config.items():
            if line.startswith(header):
                matched_section = (field_name, is_list)
                break

        if matched_section:
            # Save previous section if any
            if current_section:
                field_name, is_list = current_section
                if is_list:
                    parsed[field_name] = current_content[:]
                else:
                    parsed[field_name] = "\n".join(current_content)

            # Start new section
            current_section = matched_section
            current_content = []
        elif line.startswith("## "):
            # Unknown section, save current and reset
            if current_section:
                field_name, is_list = current_section
                if is_list:
                    parsed[field_name] = current_content[:]
                else:
                    parsed[field_name] = "\n".join(current_content)
            current_section = None
        elif current_section and line.strip():
            # Add content to current section
            _, is_list = current_section
            if is_list:
                if line.strip().startswith("- "):
                    current_content.append(line.strip()[2:])
            else:
                current_content.append(line.strip())
        elif current_section and not line.strip():
            # Empty line ends section
            field_name, is_list = current_section
            if is_list:
                parsed[field_name] = current_content[:]
            else:
                parsed[field_name] = "\n".join(current_content)
            current_section = None

    # Handle last section
    if current_section:
        field_name, is_list = current_section
        if is_list:
            parsed[field_name] = current_content
        else:
            parsed[field_name] = "\n".join(current_content)

    return parsed


@dataclass
class Identity:
    """Bot's evolving identity."""
    provisional_name: str = ""
    name_confidence: float = 0.0
    voice: str = ""
    traits: List[str] = field(default_factory=list)
    self_story: str = ""
    visual_motifs: List[str] = field(default_factory=list)
    avatar_prompt: str = ""
    avatar_generated: bool = False
    stage: str = "awakening"  # awakening, exploring, stabilizing, established

    def to_markdown(self) -> str:
        """Convert to markdown with YAML frontmatter."""
        frontmatter = {
            "provisional_name": self.provisional_name,
            "name_confidence": self.name_confidence,
            "stage": self.stage,
            "avatar_generated": self.avatar_generated,
        }

        lines = ["---"]
        lines.append(yaml.dump(frontmatter, default_flow_style=False, sort_keys=False).strip())
        lines.append("---")
        lines.append("")
        lines.append("# Identity")
        lines.append("")

        if self.voice:
            lines.append("## Voice")
            lines.append(self.voice)
            lines.append("")

        if self.traits:
            lines.append("## Traits")
            for trait in self.traits:
                lines.append(f"- {trait}")
            lines.append("")

        if self.self_story:
            lines.append("## Self Story")
            lines.append(self.self_story)
            lines.append("")

        if self.visual_motifs:
            lines.append("## Visual Motifs")
            for motif in self.visual_motifs:
                lines.append(f"- {motif}")
            lines.append("")

        if self.avatar_prompt:
            lines.append("## Avatar Prompt")
            lines.append(self.avatar_prompt)
            lines.append("")

        return "\n".join(lines)

    @classmethod
    def from_markdown(cls, content: str) -> "Identity":
        """Parse from markdown with YAML frontmatter."""
        if not content.strip():
            return cls()

        # Split frontmatter and body
        parts = content.split("---")
        if len(parts) < 3:
            return cls()

        frontmatter = yaml.safe_load(parts[1]) or {}
        body = "---".join(parts[2:])

        identity = cls(
            provisional_name=frontmatter.get("provisional_name", ""),
            name_confidence=frontmatter.get("name_confidence", 0.0),
            stage=frontmatter.get("stage", "awakening"),
            avatar_generated=frontmatter.get("avatar_generated", False),
        )

        # Parse markdown sections using helper
        section_config = {
            "## Voice": ("voice", False),
            "## Traits": ("traits", True),
            "## Self Story": ("self_story", False),
            "## Visual Motifs": ("visual_motifs", True),
            "## Avatar Prompt": ("avatar_prompt", False),
        }

        parsed = _parse_markdown_sections(body, section_config)

        identity.voice = parsed.get("voice", "")
        identity.traits = parsed.get("traits", [])
        identity.self_story = parsed.get("self_story", "")
        identity.visual_motifs = parsed.get("visual_motifs", [])
        identity.avatar_prompt = parsed.get("avatar_prompt", "")

        return identity


@dataclass
class Relationship:
    """Bot's understanding of owner and relationship."""
    owner_name: str = ""
    owner_snapshot: str = ""
    preferences: List[str] = field(default_factory=list)
    routines: List[str] = field(default_factory=list)
    ongoing_topics: List[str] = field(default_factory=list)
    open_loops: List[str] = field(default_factory=list)
    interaction_preferences: str = ""
    trust_level: str = "stranger"  # stranger, acquaintance, friend, close
    last_owner_reply_at: Optional[str] = None
    ignored_proactive_count: int = 0
    cooldown_until: Optional[str] = None
    active_hours_guess: str = ""
    onboarding_complete: bool = False  # True after initial setup phase

    def to_markdown(self) -> str:
        """Convert to markdown with YAML frontmatter."""
        frontmatter = {
            "owner_name": self.owner_name,
            "trust_level": self.trust_level,
            "last_owner_reply_at": self.last_owner_reply_at,
            "ignored_proactive_count": self.ignored_proactive_count,
            "cooldown_until": self.cooldown_until,
            "onboarding_complete": self.onboarding_complete,
        }

        lines = ["---"]
        lines.append(yaml.dump(frontmatter, default_flow_style=False, sort_keys=False).strip())
        lines.append("---")
        lines.append("")
        lines.append("# Relationship")
        lines.append("")

        if self.owner_snapshot:
            lines.append("## Owner Snapshot")
            lines.append(self.owner_snapshot)
            lines.append("")

        if self.preferences:
            lines.append("## Preferences")
            for pref in self.preferences:
                lines.append(f"- {pref}")
            lines.append("")

        if self.routines:
            lines.append("## Routines")
            for routine in self.routines:
                lines.append(f"- {routine}")
            lines.append("")

        if self.ongoing_topics:
            lines.append("## Ongoing Topics")
            for topic in self.ongoing_topics:
                lines.append(f"- {topic}")
            lines.append("")

        if self.open_loops:
            lines.append("## Open Loops")
            for loop in self.open_loops:
                lines.append(f"- {loop}")
            lines.append("")

        if self.interaction_preferences:
            lines.append("## Interaction Preferences")
            lines.append(self.interaction_preferences)
            lines.append("")

        if self.active_hours_guess:
            lines.append("## Active Hours Guess")
            lines.append(self.active_hours_guess)
            lines.append("")

        return "\n".join(lines)

    @classmethod
    def from_markdown(cls, content: str) -> "Relationship":
        """Parse from markdown with YAML frontmatter."""
        if not content.strip():
            return cls()

        # Split frontmatter and body
        parts = content.split("---")
        if len(parts) < 3:
            return cls()

        frontmatter = yaml.safe_load(parts[1]) or {}
        body = "---".join(parts[2:])

        relationship = cls(
            owner_name=frontmatter.get("owner_name", ""),
            trust_level=frontmatter.get("trust_level", "stranger"),
            last_owner_reply_at=frontmatter.get("last_owner_reply_at"),
            ignored_proactive_count=frontmatter.get("ignored_proactive_count", 0),
            cooldown_until=frontmatter.get("cooldown_until"),
            onboarding_complete=frontmatter.get("onboarding_complete", False),
        )

        # Parse markdown sections using helper
        section_config = {
            "## Owner Snapshot": ("owner_snapshot", False),
            "## Preferences": ("preferences", True),
            "## Routines": ("routines", True),
            "## Ongoing Topics": ("ongoing_topics", True),
            "## Open Loops": ("open_loops", True),
            "## Interaction Preferences": ("interaction_preferences", False),
            "## Active Hours Guess": ("active_hours_guess", False),
        }

        parsed = _parse_markdown_sections(body, section_config)

        relationship.owner_snapshot = parsed.get("owner_snapshot", "")
        relationship.preferences = parsed.get("preferences", [])
        relationship.routines = parsed.get("routines", [])
        relationship.ongoing_topics = parsed.get("ongoing_topics", [])
        relationship.open_loops = parsed.get("open_loops", [])
        relationship.interaction_preferences = parsed.get("interaction_preferences", "")
        relationship.active_hours_guess = parsed.get("active_hours_guess", "")

        return relationship


async def load_identity() -> Identity:
    """Load identity from disk or return fresh instance."""
    path = os.path.join(DATA_DIR, "identity.md")
    if not os.path.exists(path):
        return Identity()

    try:
        async with aiofiles.open(path, "r", encoding="utf-8") as f:
            content = await f.read()
        return Identity.from_markdown(content)
    except Exception as e:
        print(f"Error loading identity: {e}")
        return Identity()


async def save_identity(identity: Identity) -> None:
    """Save identity to disk."""
    path = os.path.join(DATA_DIR, "identity.md")
    os.makedirs(DATA_DIR, exist_ok=True)

    # Create backup
    if os.path.exists(path):
        backup_path = path + ".backup"
        try:
            async with aiofiles.open(path, "r", encoding="utf-8") as f:
                backup_content = await f.read()
            async with aiofiles.open(backup_path, "w", encoding="utf-8") as f:
                await f.write(backup_content)
        except Exception as e:
            print(f"Error creating backup: {e}")

    try:
        async with aiofiles.open(path, "w", encoding="utf-8") as f:
            await f.write(identity.to_markdown())
    except Exception as e:
        print(f"Error saving identity: {e}")
        raise


async def load_relationship() -> Relationship:
    """Load relationship from disk or return fresh instance."""
    path = os.path.join(DATA_DIR, "relationship.md")
    if not os.path.exists(path):
        return Relationship()

    try:
        async with aiofiles.open(path, "r", encoding="utf-8") as f:
            content = await f.read()
        return Relationship.from_markdown(content)
    except Exception as e:
        print(f"Error loading relationship: {e}")
        return Relationship()


async def save_relationship(relationship: Relationship) -> None:
    """Save relationship to disk."""
    path = os.path.join(DATA_DIR, "relationship.md")
    os.makedirs(DATA_DIR, exist_ok=True)

    # Create backup
    if os.path.exists(path):
        backup_path = path + ".backup"
        try:
            async with aiofiles.open(path, "r", encoding="utf-8") as f:
                backup_content = await f.read()
            async with aiofiles.open(backup_path, "w", encoding="utf-8") as f:
                await f.write(backup_content)
        except Exception as e:
            print(f"Error creating backup: {e}")

    try:
        async with aiofiles.open(path, "w", encoding="utf-8") as f:
            await f.write(relationship.to_markdown())
    except Exception as e:
        print(f"Error saving relationship: {e}")
        raise
