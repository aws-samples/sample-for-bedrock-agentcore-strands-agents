from pydantic import BaseModel
from typing import Optional, Literal
from datetime import datetime


class CreateKnowledgeItemRequest(BaseModel):
    title: str
    content: str
    content_type: Literal['markdown', 'html', 'pdf', 'docx', 'pptx', 'image', 'code'] = 'markdown'
    tags: Optional[list[str]] = None
    source_url: Optional[str] = None
    conversation_id: Optional[str] = None
    deliverable_id: Optional[str] = None


class KnowledgeItemResponse(BaseModel):
    id: str
    title: str
    content_type: str
    s3_key: str
    tags: Optional[list[str]] = None
    source_type: str
    source_url: Optional[str] = None
    conversation_id: Optional[str] = None
    deliverable_id: Optional[str] = None
    publish_status: str
    publish_url: Optional[str] = None
    published_at: Optional[datetime] = None
    portal_published: bool = False
    portal_category: Optional[str] = None
    portal_featured: bool = False
    author_name: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class ImportUrlRequest(BaseModel):
    url: str


class SaveDeliverableRequest(BaseModel):
    deliverable_id: str
    title: Optional[str] = None
    tags: Optional[list[str]] = None


class PublishRequest(BaseModel):
    category: Optional[Literal[
        "aws-services",
        "industry-solutions",
        "best-practices",
        "poc-cases",
    ]] = "best-practices"
    author_name: Optional[str] = ""


class PublishResponse(BaseModel):
    publish_url: str
    review_warnings: Optional[list[dict]] = None


# --- Portal Schemas (Phase 2, Requirement 8) ---

PORTAL_CATEGORIES = [
    "aws-services",
    "industry-solutions",
    "best-practices",
    "poc-cases",
]


class PublishToPortalRequest(BaseModel):
    category: Literal[
        "aws-services",
        "industry-solutions",
        "best-practices",
        "poc-cases",
    ]
    author_name: str


class PortalArticleResponse(BaseModel):
    id: str
    title: str
    content_type: str
    tags: Optional[list[str]] = None
    portal_category: Optional[str] = None
    portal_featured: bool = False
    author_name: Optional[str] = None
    publish_url: Optional[str] = None
    published_at: Optional[datetime] = None
    created_at: datetime


class PortalCategoryResponse(BaseModel):
    category_id: str
    display_name: str
    description: str
    article_count: int = 0
