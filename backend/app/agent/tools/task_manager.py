"""Task Manager tool - calls backend API instead of direct DB access."""

import json
import logging
from typing import Optional

from strands import tool

from app.agent.tools.api_client import get_api_client

logger = logging.getLogger(__name__)


class TaskManagerTool:
    """Agent tool for task management via backend API."""

    def __init__(self, user_id: str, **kwargs):
        self.user_id = user_id
        self.api = get_api_client(user_id)

    @tool
    def create_task(
        self,
        description: str,
        client: Optional[str] = None,
        due_date: Optional[str] = None,
        priority: str = "medium",
    ) -> str:
        """Create a new task for tracking client follow-ups or to-do items.

        Args:
            description: What needs to be done.
            client: Optional client name this task is associated with.
            due_date: Optional deadline in ISO format (YYYY-MM-DD or YYYY-MM-DDTHH:MM:SS).
            priority: Priority level - low, medium, high, or urgent.

        Returns:
            JSON with created task details and optional warning if no due date.
        """
        try:
            body = {"description": description, "priority": priority}
            if client:
                body["client"] = client
            if due_date:
                body["due_date"] = due_date

            result = self.api.post("/tasks", json=body)
            return json.dumps({"success": True, "task": result}, ensure_ascii=False)
        except Exception as e:
            logger.error(f"create_task error: {e}", exc_info=True)
            return json.dumps({"error": str(e)}, ensure_ascii=False)

    @tool
    def list_tasks(
        self,
        status: Optional[str] = None,
        client: Optional[str] = None,
        due_within_days: Optional[int] = None,
    ) -> str:
        """List tasks with optional filtering.

        Args:
            status: Filter by status (pending, in_progress, completed, cancelled).
            client: Filter by client name.
            due_within_days: Not yet implemented, reserved for future use.

        Returns:
            JSON list of tasks sorted by due date with overdue annotations.
        """
        try:
            params = {}
            if status:
                params["status"] = status
            if client:
                params["client"] = client

            result = self.api.get("/tasks", params=params)
            return json.dumps(result, ensure_ascii=False)
        except Exception as e:
            logger.error(f"list_tasks error: {e}", exc_info=True)
            return json.dumps({"error": str(e)}, ensure_ascii=False)

    @tool
    def complete_task(self, task_id: str) -> str:
        """Mark a task as completed.

        Args:
            task_id: The ID of the task to complete.

        Returns:
            JSON with updated task details including completed_at timestamp.
        """
        try:
            result = self.api.post(f"/tasks/{task_id}/complete")
            return json.dumps({"success": True, "task": result}, ensure_ascii=False)
        except Exception as e:
            logger.error(f"complete_task error: {e}", exc_info=True)
            return json.dumps({"error": str(e)}, ensure_ascii=False)

    @tool
    def uncomplete_task(self, task_id: str) -> str:
        """Revert a completed task back to pending status.

        Args:
            task_id: The ID of the task to revert.

        Returns:
            JSON with updated task details.
        """
        try:
            result = self.api.post(f"/tasks/{task_id}/uncomplete")
            return json.dumps({"success": True, "task": result}, ensure_ascii=False)
        except Exception as e:
            logger.error(f"uncomplete_task error: {e}", exc_info=True)
            return json.dumps({"error": str(e)}, ensure_ascii=False)

    @tool
    def delete_task(self, task_id: str) -> str:
        """Delete a task permanently.

        Args:
            task_id: The ID of the task to delete.

        Returns:
            JSON with success status.
        """
        try:
            self.api.delete(f"/tasks/{task_id}")
            return json.dumps({"success": True, "deleted": task_id}, ensure_ascii=False)
        except Exception as e:
            logger.error(f"delete_task error: {e}", exc_info=True)
            return json.dumps({"error": str(e)}, ensure_ascii=False)

    @tool
    def get_weekly_summary(self, week_offset: int = 0) -> str:
        """Get a weekly summary of tasks grouped by client.

        Args:
            week_offset: 0 for current week, -1 for last week, etc.

        Returns:
            JSON with tasks grouped by client, pending/completed counts.
        """
        try:
            result = self.api.get("/tasks/weekly-summary", params={"week_offset": week_offset})
            return json.dumps(result, ensure_ascii=False)
        except Exception as e:
            logger.error(f"get_weekly_summary error: {e}", exc_info=True)
            return json.dumps({"error": str(e)}, ensure_ascii=False)

    @tool
    def check_reminders(self) -> str:
        """Check for tasks due within the next 24 hours.

        Returns:
            JSON list of upcoming tasks that need attention.
        """
        try:
            result = self.api.get("/tasks/reminders")
            return json.dumps(result, ensure_ascii=False)
        except Exception as e:
            logger.error(f"check_reminders error: {e}", exc_info=True)
            return json.dumps({"error": str(e)}, ensure_ascii=False)
