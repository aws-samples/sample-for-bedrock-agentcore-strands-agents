"""Project management API endpoints."""

import logging
from uuid import uuid4
from typing import Optional, List
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, or_
from pydantic import BaseModel, Field

from app.core.database import get_db
from app.core.redis import get_session_storage, SessionStorage
from app.services.auth import AuthService
from app.models.project import Project, ProjectStatus
from app.models.conversation import Conversation
from app.models.task_plan import TaskPlan

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/projects", tags=["projects"])


# Request/Response Models
class CreateProjectRequest(BaseModel):
    """Request model for creating a project."""
    name: str = Field(..., min_length=1, max_length=500)
    description: Optional[str] = None
    tags: Optional[List[str]] = None


class UpdateProjectRequest(BaseModel):
    """Request model for updating a project."""
    name: Optional[str] = Field(None, min_length=1, max_length=500)
    description: Optional[str] = None
    status: Optional[ProjectStatus] = None
    progress: Optional[int] = Field(None, ge=0, le=100)
    tags: Optional[List[str]] = None


class ProjectResponse(BaseModel):
    """Response model for a project."""
    id: str
    user_id: str
    name: str
    description: Optional[str]
    status: str
    progress: int
    tags: List[str]
    metadata: dict
    created_at: str
    updated_at: str
    conversation_count: int


class ProjectListResponse(BaseModel):
    """Response model for project list."""
    projects: List[ProjectResponse]
    total: int
    page: int
    page_size: int


class ProjectAnalyticsResponse(BaseModel):
    """Response model for project analytics."""
    project_id: str
    conversation_count: int
    task_count: int
    completed_task_count: int
    average_task_duration: Optional[float]
    success_rate: float
    most_used_tools: List[dict]
    timeline_data: List[dict]


# Dependency: Get current user from session
async def get_current_user(
    token: str = Query(...),
    db: AsyncSession = Depends(get_db),
    session_storage: SessionStorage = Depends(get_session_storage),
) -> str:
    """Get current user ID from session token."""
    auth_service = AuthService(db, session_storage)
    session_info = await auth_service.validate_session(token)

    if not session_info:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    user = await auth_service.get_user_by_id(session_info["user_id"])
    if not user:
        raise HTTPException(status_code=401, detail="User not found")

    return user.id


@router.post("", response_model=ProjectResponse)
async def create_project(
    request: CreateProjectRequest,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user),
):
    """
    Create a new project.

    Args:
        request: Project creation data
        db: Database session
        user_id: Current user ID

    Returns:
        Created project
    """
    try:
        project = Project(
            id=str(uuid4()),
            user_id=user_id,
            name=request.name,
            description=request.description,
            tags=request.tags or [],
            metadata={},
        )

        db.add(project)
        await db.commit()
        await db.refresh(project)

        logger.info(f"Project created: {project.id} by user {user_id}")

        return ProjectResponse(**project.to_dict())

    except Exception as e:
        await db.rollback()
        logger.warning(f"Failed to create project: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to create project")


@router.get("", response_model=ProjectListResponse)
async def list_projects(
    status: Optional[ProjectStatus] = Query(None, description="Filter by status"),
    tags: Optional[str] = Query(None, description="Filter by tags (comma-separated)"),
    search: Optional[str] = Query(None, description="Search by name"),
    sort_by: str = Query("updated_at", description="Sort field (created_at, updated_at, name)"),
    sort_order: str = Query("desc", description="Sort order (asc, desc)"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user),
):
    """
    List projects with filtering, sorting, and pagination.

    Args:
        status: Filter by project status
        tags: Filter by tags (comma-separated)
        search: Search by project name
        sort_by: Sort field
        sort_order: Sort order
        page: Page number
        page_size: Items per page
        db: Database session
        user_id: Current user ID

    Returns:
        Paginated project list
    """
    try:
        # Build query
        query = select(Project).where(Project.user_id == user_id)

        # Apply filters
        if status:
            query = query.where(Project.status == status)

        if search:
            query = query.where(Project.name.ilike(f"%{search}%"))

        if tags:
            tag_list = [tag.strip() for tag in tags.split(",")]
            # Filter projects that have any of the specified tags
            # This is a simplified approach; for production, consider JSON_CONTAINS
            for tag in tag_list:
                query = query.where(Project.tags.like(f"%{tag}%"))

        # Count total
        count_query = select(func.count()).select_from(query.subquery())
        total_result = await db.execute(count_query)
        total = total_result.scalar() or 0

        # Apply sorting
        sort_column = getattr(Project, sort_by, Project.updated_at)
        if sort_order == "asc":
            query = query.order_by(sort_column.asc())
        else:
            query = query.order_by(sort_column.desc())

        # Apply pagination
        offset = (page - 1) * page_size
        query = query.offset(offset).limit(page_size)

        # Execute query
        result = await db.execute(query)
        projects = result.scalars().all()

        # Convert to response models
        project_responses = []
        for project in projects:
            # Count conversations for this project
            conv_count_query = select(func.count()).where(
                Conversation.project_id == project.id
            )
            conv_count_result = await db.execute(conv_count_query)
            conv_count = conv_count_result.scalar() or 0

            project_dict = project.to_dict()
            project_dict["conversation_count"] = conv_count
            project_responses.append(ProjectResponse(**project_dict))

        return ProjectListResponse(
            projects=project_responses,
            total=total,
            page=page,
            page_size=page_size,
        )

    except Exception as e:
        logger.warning(f"Failed to list projects: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to list projects")


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(
    project_id: str,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user),
):
    """
    Get a project by ID.

    Args:
        project_id: Project ID
        db: Database session
        user_id: Current user ID

    Returns:
        Project details
    """
    try:
        result = await db.execute(
            select(Project).where(
                and_(Project.id == project_id, Project.user_id == user_id)
            )
        )
        project = result.scalar_one_or_none()

        if not project:
            raise HTTPException(status_code=404, detail="Project not found")

        # Count conversations
        conv_count_query = select(func.count()).where(
            Conversation.project_id == project_id
        )
        conv_count_result = await db.execute(conv_count_query)
        conv_count = conv_count_result.scalar() or 0

        project_dict = project.to_dict()
        project_dict["conversation_count"] = conv_count

        return ProjectResponse(**project_dict)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get project: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to get project")


@router.patch("/{project_id}", response_model=ProjectResponse)
async def update_project(
    project_id: str,
    request: UpdateProjectRequest,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user),
):
    """
    Update a project.

    Args:
        project_id: Project ID
        request: Update data
        db: Database session
        user_id: Current user ID

    Returns:
        Updated project
    """
    try:
        result = await db.execute(
            select(Project).where(
                and_(Project.id == project_id, Project.user_id == user_id)
            )
        )
        project = result.scalar_one_or_none()

        if not project:
            raise HTTPException(status_code=404, detail="Project not found")

        # Update fields
        if request.name is not None:
            project.name = request.name
        if request.description is not None:
            project.description = request.description
        if request.status is not None:
            project.status = request.status
        if request.progress is not None:
            project.progress = request.progress
        if request.tags is not None:
            project.tags = request.tags

        await db.commit()
        await db.refresh(project)

        logger.info(f"Project updated: {project_id}")

        # Count conversations
        conv_count_query = select(func.count()).where(
            Conversation.project_id == project_id
        )
        conv_count_result = await db.execute(conv_count_query)
        conv_count = conv_count_result.scalar() or 0

        project_dict = project.to_dict()
        project_dict["conversation_count"] = conv_count

        return ProjectResponse(**project_dict)

    except HTTPException:
        raise
    except Exception as e:
        await db.rollback()
        logger.error(f"Failed to update project: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to update project")


@router.delete("/{project_id}")
async def delete_project(
    project_id: str,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user),
):
    """
    Delete a project.

    Args:
        project_id: Project ID
        db: Database session
        user_id: Current user ID

    Returns:
        Success message
    """
    try:
        result = await db.execute(
            select(Project).where(
                and_(Project.id == project_id, Project.user_id == user_id)
            )
        )
        project = result.scalar_one_or_none()

        if not project:
            raise HTTPException(status_code=404, detail="Project not found")

        await db.delete(project)
        await db.commit()

        logger.info(f"Project deleted: {project_id}")

        return {"success": True, "message": "Project deleted successfully"}

    except HTTPException:
        raise
    except Exception as e:
        await db.rollback()
        logger.error(f"Failed to delete project: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to delete project")


@router.get("/{project_id}/analytics", response_model=ProjectAnalyticsResponse)
async def get_project_analytics(
    project_id: str,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user),
):
    """
    Get analytics for a project.

    Args:
        project_id: Project ID
        db: Database session
        user_id: Current user ID

    Returns:
        Project analytics
    """
    try:
        # Verify project ownership
        result = await db.execute(
            select(Project).where(
                and_(Project.id == project_id, Project.user_id == user_id)
            )
        )
        project = result.scalar_one_or_none()

        if not project:
            raise HTTPException(status_code=404, detail="Project not found")

        # Count conversations
        conv_count_query = select(func.count()).where(
            Conversation.project_id == project_id
        )
        conv_count_result = await db.execute(conv_count_query)
        conversation_count = conv_count_result.scalar() or 0

        # Get conversation IDs for this project
        conv_ids_query = select(Conversation.id).where(
            Conversation.project_id == project_id
        )
        conv_ids_result = await db.execute(conv_ids_query)
        conversation_ids = [row[0] for row in conv_ids_result.fetchall()]

        # Count tasks
        task_count = 0
        completed_task_count = 0
        total_duration = 0.0
        duration_count = 0

        if conversation_ids:
            # Count total tasks
            task_count_query = select(func.count()).where(
                TaskPlan.conversation_id.in_(conversation_ids)
            )
            task_count_result = await db.execute(task_count_query)
            task_count = task_count_result.scalar() or 0

            # Count completed tasks and calculate average duration
            # Note: We don't have duration in the schema yet, so we'll skip for now
            completed_query = select(TaskPlan).where(
                and_(
                    TaskPlan.conversation_id.in_(conversation_ids),
                    TaskPlan.status == "completed"
                )
            )
            completed_result = await db.execute(completed_query)
            completed_tasks = completed_result.scalars().all()
            completed_task_count = len(completed_tasks)

        # Calculate success rate
        success_rate = (
            (completed_task_count / task_count * 100)
            if task_count > 0
            else 0.0
        )

        # TODO: Implement most_used_tools and timeline_data
        # These would require additional queries on subtasks

        return ProjectAnalyticsResponse(
            project_id=project_id,
            conversation_count=conversation_count,
            task_count=task_count,
            completed_task_count=completed_task_count,
            average_task_duration=None,  # TODO: Implement
            success_rate=success_rate,
            most_used_tools=[],  # TODO: Implement
            timeline_data=[],  # TODO: Implement
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get project analytics: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to get project analytics")
