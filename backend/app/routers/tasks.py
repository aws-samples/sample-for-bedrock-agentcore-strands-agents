"""Tasks API router for SA task management."""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthenticatedUser, get_current_user
from app.core.database import get_db
from app.schemas.task import (
    CreateTaskRequest,
    UpdateTaskRequest,
    TaskResponse,
    WeeklySummaryResponse,
)
from app.services.task_service import TaskService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/tasks", tags=["tasks"])


async def get_task_service(db: AsyncSession = Depends(get_db)) -> TaskService:
    return TaskService(db)


def _task_to_response(task, is_overdue: bool = False) -> TaskResponse:
    return TaskResponse(
        id=task.id,
        description=task.description,
        client=task.client,
        priority=task.priority.value if task.priority else "medium",
        status=task.status.value if task.status else "pending",
        due_date=task.due_date,
        completed_at=task.completed_at,
        conversation_id=task.conversation_id,
        notes=task.notes,
        is_overdue=is_overdue,
        created_at=task.created_at,
    )


@router.get("")
async def list_tasks(
    status: Optional[str] = Query(None),
    client: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: AuthenticatedUser = Depends(get_current_user),
    service: TaskService = Depends(get_task_service),
):
    """List tasks with optional filtering."""
    items = await service.list_tasks(
        user_id=user.user_id, status=status, client=client, limit=limit, offset=offset,
    )
    return {"tasks": [_task_to_response(i["task"], i["is_overdue"]) for i in items]}


@router.post("", response_model=TaskResponse, status_code=201)
async def create_task(
    req: CreateTaskRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    service: TaskService = Depends(get_task_service),
):
    """Create a new task. Sends email reminder with .ics if due_date is set."""
    result = await service.create(
        user_id=user.user_id,
        description=req.description,
        client=req.client,
        due_date=req.due_date,
        priority=req.priority,
    )
    task = result["task"]

    # Send email reminder if due_date is set
    if task.due_date and user.email:
        try:
            from app.core.email import send_task_reminder_email
            await send_task_reminder_email(
                to_email=user.email,
                task_description=task.description,
                client=task.client,
                due_date=task.due_date,
                task_id=task.id,
                priority=req.priority or "medium",
                timezone=getattr(user.user, 'timezone', None) or "Asia/Shanghai",
            )
        except Exception as e:
            logger.warning(f"Failed to send reminder email: {e}")

    return _task_to_response(task)


@router.put("/{task_id}", response_model=TaskResponse)
async def update_task(
    task_id: str,
    req: UpdateTaskRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    service: TaskService = Depends(get_task_service),
):
    """Update a task."""
    updates = req.model_dump(exclude_unset=True)
    task = await service.update(task_id, user.user_id, **updates)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return _task_to_response(task)


@router.post("/{task_id}/complete", response_model=TaskResponse)
async def complete_task(
    task_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    service: TaskService = Depends(get_task_service),
):
    """Mark a task as completed."""
    task = await service.complete(task_id, user.user_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return _task_to_response(task)

@router.post("/{task_id}/uncomplete", response_model=TaskResponse)
async def uncomplete_task(
    task_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    service: TaskService = Depends(get_task_service),
):
    """Revert a completed task back to pending."""
    task = await service.uncomplete(task_id, user.user_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return _task_to_response(task)


@router.delete("/{task_id}", status_code=204)
async def delete_task(
    task_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    service: TaskService = Depends(get_task_service),
):
    """Delete a task."""
    if not await service.delete(task_id, user.user_id):
        raise HTTPException(status_code=404, detail="Task not found")




@router.get("/weekly-summary")
async def weekly_summary(
    week_offset: int = Query(0),
    user: AuthenticatedUser = Depends(get_current_user),
    service: TaskService = Depends(get_task_service),
):
    """Get weekly task summary grouped by client."""
    summary = await service.get_weekly_summary(user.user_id, week_offset)
    by_client_resp = {}
    for client_name, tasks in summary["by_client"].items():
        by_client_resp[client_name] = [_task_to_response(t).model_dump() for t in tasks]

    return {
        "week_start": summary["week_start"].isoformat(),
        "week_end": summary["week_end"].isoformat(),
        "by_client": by_client_resp,
        "total_pending": summary["total_pending"],
        "total_completed": summary["total_completed"],
    }


@router.get("/reminders")
async def get_reminders(
    user: AuthenticatedUser = Depends(get_current_user),
    service: TaskService = Depends(get_task_service),
):
    """Get tasks due within 24 hours."""
    tasks = await service.get_due_reminders(user.user_id)
    return {
        "reminders": [_task_to_response(t).model_dump() for t in tasks],
        "count": len(tasks),
    }
