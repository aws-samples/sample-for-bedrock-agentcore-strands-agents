"""Task management service for SA task tracking."""

import logging
import uuid
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import select, desc, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.sa_task import SATask, SATaskStatus, TaskPriority

logger = logging.getLogger(__name__)


class TaskService:
    """Service for SA task CRUD and weekly summaries."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def create(
        self,
        user_id: str,
        description: str,
        client: Optional[str] = None,
        due_date: Optional[datetime] = None,
        priority: str = "medium",
        conversation_id: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> dict:
        """Create a task. Returns dict with task + optional warning."""
        task = SATask(
            id=str(uuid.uuid4()),
            user_id=user_id,
            description=description,
            client=client,
            due_date=due_date,
            priority=TaskPriority(priority),
            conversation_id=conversation_id,
            notes=notes,
        )
        self.db.add(task)
        await self.db.flush()
        await self.db.refresh(task)

        result = {"task": task}
        if due_date is None:
            result["warning"] = "No due date set. Consider adding a deadline."
        return result

    async def list_tasks(
        self,
        user_id: str,
        status: Optional[str] = None,
        client: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict]:
        """List tasks sorted by due date, with overdue annotation."""
        stmt = select(SATask).where(SATask.user_id == user_id)

        if status:
            stmt = stmt.where(SATask.status == SATaskStatus(status))
        if client:
            stmt = stmt.where(SATask.client == client)

        # Sort: tasks with due dates first (ascending), then no-date tasks
        stmt = stmt.order_by(
            SATask.due_date.is_(None),
            SATask.due_date,
            desc(SATask.created_at),
        ).limit(limit).offset(offset)

        result = await self.db.execute(stmt)
        tasks = list(result.scalars().all())

        now = datetime.utcnow()
        return [
            {
                "task": t,
                "is_overdue": (
                    t.due_date is not None
                    and t.due_date < now
                    and t.status not in (SATaskStatus.COMPLETED, SATaskStatus.CANCELLED)
                ),
            }
            for t in tasks
        ]

    async def get_task(self, task_id: str, user_id: str) -> Optional[SATask]:
        """Get a single task by ID, scoped to user."""
        result = await self.db.execute(
            select(SATask)
            .where(SATask.id == task_id)
            .where(SATask.user_id == user_id)
        )
        return result.scalar_one_or_none()

    async def delete(self, task_id: str, user_id: str) -> bool:
        """Delete a task. Returns True if deleted."""
        task = await self.get_task(task_id, user_id)
        if not task:
            return False
        await self.db.delete(task)
        await self.db.flush()
        return True

    async def update(
        self,
        task_id: str,
        user_id: str,
        **kwargs,
    ) -> Optional[SATask]:
        """Update task fields."""
        task = await self.get_task(task_id, user_id)
        if not task:
            return None

        for key, value in kwargs.items():
            if value is not None and hasattr(task, key):
                if key == "priority":
                    value = TaskPriority(value)
                setattr(task, key, value)

        await self.db.flush()
        await self.db.refresh(task)
        return task

    async def complete(self, task_id: str, user_id: str) -> Optional[SATask]:
        """Mark a task as completed."""
        task = await self.get_task(task_id, user_id)
        if not task:
            return None

        task.status = SATaskStatus.COMPLETED
        task.completed_at = datetime.utcnow()
        await self.db.flush()
        await self.db.refresh(task)
        return task
    async def uncomplete(self, task_id: str, user_id: str) -> Optional[SATask]:
        """Revert a completed task back to pending."""
        task = await self.get_task(task_id, user_id)
        if not task:
            return None

        task.status = SATaskStatus.PENDING
        task.completed_at = None
        await self.db.flush()
        await self.db.refresh(task)
        return task



    async def get_weekly_summary(
        self, user_id: str, week_offset: int = 0,
    ) -> dict:
        """Get tasks grouped by client for a given week."""
        now = datetime.utcnow()
        # Calculate week boundaries (Monday to Sunday)
        start_of_week = now - timedelta(days=now.weekday()) + timedelta(weeks=week_offset)
        start_of_week = start_of_week.replace(hour=0, minute=0, second=0, microsecond=0)
        end_of_week = start_of_week + timedelta(days=7)

        result = await self.db.execute(
            select(SATask).where(
                SATask.user_id == user_id,
                SATask.created_at >= start_of_week,
                SATask.created_at < end_of_week,
            ).order_by(SATask.due_date)
        )
        tasks = list(result.scalars().all())

        by_client: dict[str, list] = {}
        total_pending = 0
        total_completed = 0

        for t in tasks:
            client_key = t.client or "Unassigned"
            by_client.setdefault(client_key, []).append(t)
            if t.status == SATaskStatus.COMPLETED:
                total_completed += 1
            else:
                total_pending += 1

        return {
            "week_start": start_of_week,
            "week_end": end_of_week,
            "by_client": by_client,
            "total_pending": total_pending,
            "total_completed": total_completed,
        }

    async def get_due_reminders(self, user_id: str) -> list[SATask]:
        """Get tasks due within the next 24 hours."""
        now = datetime.utcnow()
        deadline = now + timedelta(hours=24)

        result = await self.db.execute(
            select(SATask).where(
                SATask.user_id == user_id,
                SATask.due_date >= now,
                SATask.due_date <= deadline,
                SATask.status.in_([SATaskStatus.PENDING, SATaskStatus.IN_PROGRESS]),
            ).order_by(SATask.due_date)
        )
        return list(result.scalars().all())
