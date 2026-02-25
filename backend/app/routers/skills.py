"""Skills management API router."""

import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthenticatedUser, get_current_user
from app.core.database import get_db
from app.schemas.skill import (
    InstallFromGitHubRequest,
    InstallSkillRequest,
    InstallSkillResponse,
    SkillResponse,
)
from app.services.skill_service import (
    disable_skill,
    enable_skill,
    install_from_github,
    install_skill,
    list_skills_for_user,
    uninstall_skill,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/skills", tags=["skills"])


def _require_admin(user: AuthenticatedUser) -> None:
    """Raise 403 if the user is not an admin or super_admin."""
    if user.user.role not in ("admin", "super_admin"):
        raise HTTPException(status_code=403, detail="Admin access required")


@router.get("", response_model=list[SkillResponse])
async def get_skills(
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[SkillResponse]:
    """List all installed Agent Skills with per-user enabled status."""
    skills = await list_skills_for_user(db, user.user_id)
    return [SkillResponse(**s) for s in skills]


@router.post("/{name}/enable")
async def enable_skill_endpoint(
    name: str,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Enable a skill for the current user's agent."""
    await enable_skill(db, user.user_id, name)
    return {"success": True}


@router.post("/{name}/disable")
async def disable_skill_endpoint(
    name: str,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Disable a skill for the current user's agent."""
    await disable_skill(db, user.user_id, name)
    return {"success": True}


@router.post("/install", response_model=InstallSkillResponse)
async def install_skill_endpoint(
    req: InstallSkillRequest,
    user: AuthenticatedUser = Depends(get_current_user),
) -> InstallSkillResponse:
    """Install a custom Agent Skill. Admin only."""
    _require_admin(user)

    success, error, skill_info = install_skill(
        skill_md_content=req.skill_md_content,
        resources=req.resources,
    )

    if not success:
        return InstallSkillResponse(success=False, error=error)

    return InstallSkillResponse(
        success=True,
        skill=SkillResponse(**skill_info) if skill_info else None,
    )


@router.delete("/{name}")
async def uninstall_skill_endpoint(
    name: str,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    """Uninstall a custom Agent Skill. Admin only. Preset skills cannot be removed."""
    _require_admin(user)

    success, error = uninstall_skill(name)
    if not success:
        raise HTTPException(status_code=400, detail=error)
    return {"success": True}


@router.post("/install-from-github", response_model=InstallSkillResponse)
async def install_from_github_endpoint(
    req: InstallFromGitHubRequest,
    user: AuthenticatedUser = Depends(get_current_user),
) -> InstallSkillResponse:
    """Install a skill from a GitHub repository URL. Admin only."""
    _require_admin(user)

    success, error, skill_info = await install_from_github(req.github_url)

    if not success:
        return InstallSkillResponse(success=False, error=error)

    return InstallSkillResponse(
        success=True,
        skill=SkillResponse(**skill_info) if skill_info else None,
    )
