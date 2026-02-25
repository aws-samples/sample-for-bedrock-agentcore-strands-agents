from pydantic import BaseModel
from typing import Optional, Literal
from datetime import datetime


class DeliverableResponse(BaseModel):
    id: str
    conversation_id: str
    name: str
    type: Literal["image", "video", "document", "webpage"]
    url: str
    preview_url: Optional[str] = None
    size: int
    created_at: datetime


class LibraryResponse(BaseModel):
    deliverables: list[DeliverableResponse]
    next_token: Optional[str] = None
