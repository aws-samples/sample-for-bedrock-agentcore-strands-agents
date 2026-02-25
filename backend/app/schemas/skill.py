"""Pydantic schemas for Skill management API."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class InstallSkillRequest(BaseModel):
    """Request to install a custom Agent Skill."""
    skill_md_content: str = Field(..., description="Full content of SKILL.md file")
    resources: Optional[dict[str, str]] = Field(
        None,
        description="Optional additional resource files: {relative_path: content}",
    )


class InstallFromGitHubRequest(BaseModel):
    """Request to install a skill from a GitHub repository."""
    github_url: str = Field(..., description="GitHub URL pointing to a skill directory containing SKILL.md")


class SkillResponse(BaseModel):
    """Response representing an installed Agent Skill."""
    name: str
    description: str
    source: str  # "preset" or "custom"
    has_references: bool = False
    has_templates: bool = False
    has_scripts: bool = False
    is_enabled: bool = True


class InstallSkillResponse(BaseModel):
    """Response after installing a skill."""
    success: bool
    skill: Optional[SkillResponse] = None
    error: Optional[str] = None


class SecurityAuditResult(BaseModel):
    """Result of a security audit on skill content."""
    passed: bool
    issues: list[str] = []
