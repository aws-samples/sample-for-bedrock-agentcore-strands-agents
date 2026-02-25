"""
Property-Based Tests for SkillLoader.

P14: Skill metadata format validation
P15: Metadata total token limit
"""

import os
import pytest
from hypothesis import given, strategies as st, settings

from app.agent.skills.loader import SkillLoader


# Path to the installed skills directory
INSTALLED_SKILLS_DIR = os.path.join(
    os.path.dirname(__file__), "..", "app", "agent", "skills", "installed"
)


class TestP14SkillMetadataFormat:
    """P14: All installed SKILL.md files must contain valid YAML frontmatter
    with 'name' and 'description' fields.

    **Validates: Requirements 7.1, 7.6**
    """

    def test_all_installed_skills_have_valid_frontmatter(self):
        """Every SKILL.md in installed/ must have name + description in YAML frontmatter."""
        loader = SkillLoader(skill_directory=INSTALLED_SKILLS_DIR)

        skill_dirs = [
            d for d in os.listdir(INSTALLED_SKILLS_DIR)
            if os.path.isdir(os.path.join(INSTALLED_SKILLS_DIR, d))
        ]
        assert len(skill_dirs) > 0, "No skill directories found"

        for skill_dir_name in skill_dirs:
            skill_md_path = os.path.join(INSTALLED_SKILLS_DIR, skill_dir_name, "SKILL.md")
            assert os.path.isfile(skill_md_path), (
                f"Skill '{skill_dir_name}' missing SKILL.md"
            )

            with open(skill_md_path, "r", encoding="utf-8") as f:
                content = f.read()

            fm = loader._parse_frontmatter(content)
            assert "name" in fm, (
                f"Skill '{skill_dir_name}' SKILL.md missing 'name' in frontmatter"
            )
            assert "description" in fm, (
                f"Skill '{skill_dir_name}' SKILL.md missing 'description' in frontmatter"
            )
            assert len(fm["name"].strip()) > 0, (
                f"Skill '{skill_dir_name}' has empty 'name'"
            )
            assert len(fm["description"].strip()) > 0, (
                f"Skill '{skill_dir_name}' has empty 'description'"
            )

    @given(
        name=st.text(
            alphabet=st.characters(whitelist_categories=("L", "N", "Pd")),
            min_size=1, max_size=50,
        ),
        description=st.text(
            alphabet=st.characters(whitelist_categories=("L", "N", "P", "S", "Z"),
                                   whitelist_characters=" "),
            min_size=1, max_size=200,
        ).filter(lambda s: s.strip()),
    )
    @settings(max_examples=30)
    def test_frontmatter_parsing_roundtrip(self, name: str, description: str):
        """Generated YAML frontmatter with name+description must parse correctly."""
        from hypothesis import assume
        assume("---" not in description)
        assume("\n" not in name and "\n" not in description)
        assume(":" not in name)
        # Exclude control/whitespace chars that YAML strips
        assume(description == description.strip())

        content = f"---\nname: {name}\ndescription: {description}\n---\n\n# Skill Content"
        loader = SkillLoader()
        fm = loader._parse_frontmatter(content)

        assert fm.get("name") == name
        assert fm.get("description") == description


class TestP15MetadataTokenLimit:
    """P15: Total metadata (name + description) for all skills must not exceed ~2000 tokens.

    **Validates: Requirements 13.7**
    """

    def test_total_metadata_within_token_limit(self):
        """load_metadata() output must stay within the 6000 char (~2000 token) budget."""
        loader = SkillLoader(skill_directory=INSTALLED_SKILLS_DIR)
        metadata_str = loader.load_metadata()

        # The loader caps at 6000 chars (~2000 tokens at ~3 chars/token)
        assert len(metadata_str) <= 6000, (
            f"Metadata string is {len(metadata_str)} chars, exceeds 6000 char limit"
        )

    def test_metadata_loads_all_installed_skills(self):
        """load_metadata() should include all installed skills (within budget)."""
        loader = SkillLoader(skill_directory=INSTALLED_SKILLS_DIR)
        metadata_str = loader.load_metadata()

        skill_dirs = [
            d for d in os.listdir(INSTALLED_SKILLS_DIR)
            if os.path.isdir(os.path.join(INSTALLED_SKILLS_DIR, d))
            and os.path.isfile(os.path.join(INSTALLED_SKILLS_DIR, d, "SKILL.md"))
        ]

        # All 6 preset skills should be loaded
        assert len(loader.skill_metadata) == len(skill_dirs), (
            f"Expected {len(skill_dirs)} skills, got {len(loader.skill_metadata)}"
        )

    @given(
        num_skills=st.integers(min_value=1, max_value=20),
    )
    @settings(max_examples=10)
    def test_metadata_respects_char_limit_with_many_skills(self, num_skills: int, tmp_path_factory):
        """Even with many skills, load_metadata() must stay within char limit."""
        tmp_dir = tmp_path_factory.mktemp("skills")

        for i in range(num_skills):
            skill_dir = tmp_dir / f"skill-{i}"
            skill_dir.mkdir()
            skill_md = skill_dir / "SKILL.md"
            # Create a skill with a long description to stress the limit
            desc = f"This is skill number {i} with a moderately long description for testing purposes"
            skill_md.write_text(
                f"---\nname: skill-{i}\ndescription: {desc}\n---\n\n# Skill {i}\n"
            )

        loader = SkillLoader(skill_directory=str(tmp_dir))
        metadata_str = loader.load_metadata()

        assert len(metadata_str) <= 6000, (
            f"Metadata is {len(metadata_str)} chars with {num_skills} skills, exceeds limit"
        )
