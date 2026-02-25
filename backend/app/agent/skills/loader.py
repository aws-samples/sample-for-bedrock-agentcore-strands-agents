"""
Agent Skills Loader - Progressive Disclosure.

Scans installed skills, extracts YAML frontmatter metadata,
and provides layered access to skill content.
"""

import logging
import os
import re
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class SkillMeta:
    """Metadata extracted from a SKILL.md YAML frontmatter."""
    name: str
    description: str
    path: str  # Full path to the skill directory
    required_tools: list[str]  # Domain tool names declared by the skill


class SkillLoader:
    """Agent Skills loader with progressive disclosure."""

    def __init__(self, skill_directory: Optional[str] = None):
        if skill_directory is None:
            skill_directory = os.environ.get(
                "SKILL_DIRECTORY",
                os.path.join(os.path.dirname(__file__), "installed"),
            )
        self.skill_directory = skill_directory
        self.skill_metadata: dict[str, SkillMeta] = {}

    def _parse_frontmatter(self, content: str) -> dict:
        """Extract YAML frontmatter from SKILL.md content.

        Supports simple ``key: value`` pairs and list fields (``key:``
        followed by ``- item`` lines).
        """
        match = re.match(r'^---\s*\n(.*?)\n---\s*\n', content, re.DOTALL)
        if not match:
            return {}

        frontmatter: dict = {}
        current_key: str | None = None
        current_list: list[str] | None = None

        for line in match.group(1).strip().split('\n'):
            stripped = line.strip()
            # List item continuation
            if stripped.startswith('- ') and current_key is not None and current_list is not None:
                current_list.append(stripped[2:].strip())
                continue
            # Flush any pending list
            if current_key is not None and current_list is not None:
                frontmatter[current_key] = current_list
                current_key = None
                current_list = None
            # Key-value or key-with-list
            if ':' in stripped:
                key, _, value = stripped.partition(':')
                key = key.strip()
                value = value.strip()
                if value:
                    frontmatter[key] = value
                else:
                    # Value is empty — might be a list on following lines
                    current_key = key
                    current_list = []

        # Flush trailing list
        if current_key is not None and current_list is not None:
            frontmatter[current_key] = current_list

        return frontmatter

    def load_metadata(self, enabled_skills: Optional[list[str]] = None) -> str:
        """Layer 1: Scan all SKILL.md files, extract name + description.

        Args:
            enabled_skills: If provided, only include skills whose name is in
                this list. ``None`` means include all skills.

        Returns a formatted string for injection into the system prompt.
        Total output is capped at ~2000 tokens.
        """
        self.skill_metadata.clear()

        if not os.path.isdir(self.skill_directory):
            logger.warning(f"Skill directory not found: {self.skill_directory}")
            return "No skills installed."

        lines = []
        total_chars = 0
        max_chars = 6000  # ~2000 tokens at ~3 chars/token

        for entry in sorted(os.listdir(self.skill_directory)):
            skill_dir = os.path.join(self.skill_directory, entry)
            skill_md = os.path.join(skill_dir, "SKILL.md")

            if not os.path.isfile(skill_md):
                continue

            try:
                with open(skill_md, "r", encoding="utf-8") as f:
                    content = f.read()

                fm = self._parse_frontmatter(content)
                name = fm.get("name", entry)
                description = fm.get("description", "No description")

                # Filter to only enabled skills when a list is provided
                if enabled_skills is not None and name not in enabled_skills:
                    continue

                meta = SkillMeta(name=name, description=description, path=skill_dir,
                                 required_tools=fm.get("tools", []))
                self.skill_metadata[name] = meta

                line = f"- {name}: {description}"
                if total_chars + len(line) > max_chars:
                    break
                lines.append(line)
                total_chars += len(line)

            except Exception as e:
                logger.warning(f"Failed to load skill {entry}: {e}")

        if not lines:
            return "No skills installed."

        logger.info(f"Loaded metadata for {len(lines)} skills")
        return "Available Skills:\n" + "\n".join(lines)

    def get_required_domain_tools(self) -> list[str]:
        """Return deduplicated list of domain tool names required by loaded skills.

        Must be called after ``load_metadata()`` so that ``skill_metadata``
        is populated.
        """
        tools: set[str] = set()
        for meta in self.skill_metadata.values():
            tools.update(meta.required_tools)
        return sorted(tools)

    def load_full_skill(self, skill_name: str) -> Optional[str]:
        """Layer 2: Read the full SKILL.md content for a matched skill."""
        meta = self.skill_metadata.get(skill_name)
        if not meta:
            return None

        skill_md = os.path.join(meta.path, "SKILL.md")
        try:
            with open(skill_md, "r", encoding="utf-8") as f:
                return f.read()
        except Exception as e:
            logger.error(f"Failed to read skill {skill_name}: {e}")
            return None

    def load_resource(self, skill_name: str, resource_path: str) -> Optional[str]:
        """Layer 3: Read an additional resource file from a skill."""
        meta = self.skill_metadata.get(skill_name)
        if not meta:
            return None

        full_path = os.path.join(meta.path, resource_path)
        # Security: prevent path traversal
        real_path = os.path.realpath(full_path)
        real_skill = os.path.realpath(meta.path)
        if not real_path.startswith(real_skill):
            logger.warning(f"Path traversal attempt: {resource_path}")
            return None

        try:
            with open(full_path, "r", encoding="utf-8") as f:
                return f.read()
        except Exception as e:
            logger.error(f"Failed to read resource {resource_path}: {e}")
            return None
