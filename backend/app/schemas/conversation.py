from pydantic import BaseModel
from typing import Optional, Literal
from datetime import datetime


class CreateConversationRequest(BaseModel):
    template_id: Optional[str] = None


class ConversationResponse(BaseModel):
    id: str
    user_id: str
    title: str
    created_at: datetime
    updated_at: datetime
    status: Literal["active", "completed", "error"]
    task_status: Optional[Literal["running", "stopped", "completed", "error"]] = None


class MessageResponse(BaseModel):
    id: str
    conversation_id: str
    role: Literal["user", "assistant"]
    content: str
    files: Optional[list[str]] = None
    # Full uploaded file info for user messages (id, filename, content_type, size, url)
    uploaded_files: Optional[list[dict]] = None
    execution_data: Optional[dict] = None  # Execution steps, tool calls, etc.
    created_at: datetime


class ConversationListResponse(BaseModel):
    conversations: list[ConversationResponse]
    next_token: Optional[str] = None


class ConversationDetailResponse(BaseModel):
    conversation: ConversationResponse
    messages: list[MessageResponse]
