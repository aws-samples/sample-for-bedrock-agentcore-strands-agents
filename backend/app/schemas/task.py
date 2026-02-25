from pydantic import BaseModel
from typing import Optional, Literal
from datetime import datetime


class CreateTaskRequest(BaseModel):
    description: str
    client: Optional[str] = None
    due_date: Optional[datetime] = None
    priority: Literal['low', 'medium', 'high', 'urgent'] = 'medium'


class UpdateTaskRequest(BaseModel):
    description: Optional[str] = None
    client: Optional[str] = None
    due_date: Optional[datetime] = None
    priority: Optional[Literal['low', 'medium', 'high', 'urgent']] = None
    notes: Optional[str] = None


class TaskResponse(BaseModel):
    id: str
    description: str
    client: Optional[str] = None
    priority: str
    status: str
    due_date: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    conversation_id: Optional[str] = None
    notes: Optional[str] = None
    is_overdue: bool = False
    created_at: datetime


class WeeklySummaryResponse(BaseModel):
    week_start: datetime
    week_end: datetime
    by_client: dict[str, list[TaskResponse]]
    total_pending: int
    total_completed: int
