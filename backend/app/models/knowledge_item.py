"""KnowledgeItem model for the personal knowledge base."""

from uuid import uuid4

from sqlalchemy import Boolean, Column, String, DateTime, Enum, ForeignKey, JSON, func
from sqlalchemy.orm import relationship
import enum

from app.core.database import Base


class ContentType(str, enum.Enum):
    """Knowledge item content type."""
    MARKDOWN = "markdown"
    HTML = "html"
    PDF = "pdf"
    DOCX = "docx"
    PPTX = "pptx"
    IMAGE = "image"
    CODE = "code"


class SourceType(str, enum.Enum):
    """Knowledge item source type."""
    MANUAL = "manual"
    CONVERSATION = "conversation"
    URL_IMPORT = "url_import"
    FILE_UPLOAD = "file_upload"


class PublishStatus(str, enum.Enum):
    """Knowledge item publish status."""
    DRAFT = "draft"
    REVIEWING = "reviewing"
    PUBLISHED = "published"
    REJECTED = "rejected"


class KnowledgeItem(Base):
    """Knowledge base item model for storing SA resources."""
    __tablename__ = "knowledge_items"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id = Column(
        String(255),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    title = Column(String(500), nullable=False)
    content_type = Column(Enum(ContentType, values_callable=lambda x: [e.value for e in x]), nullable=False)
    s3_key = Column(String(1000), nullable=False)
    tags = Column(JSON, nullable=True)  # ["EC2", "client-A", "migration-plan"]
    source_type = Column(Enum(SourceType, values_callable=lambda x: [e.value for e in x]), default=SourceType.MANUAL)
    source_url = Column(String(2000), nullable=True)
    conversation_id = Column(
        String(36),
        ForeignKey("conversations.id", ondelete="SET NULL"),
        nullable=True
    )
    deliverable_id = Column(String(36), nullable=True)
    publish_status = Column(Enum(PublishStatus, values_callable=lambda x: [e.value for e in x]), default=PublishStatus.DRAFT)
    publish_url = Column(String(1000), nullable=True)
    published_at = Column(DateTime, nullable=True)
    portal_published = Column(Boolean, default=False, index=True)
    portal_category = Column(String(100), nullable=True, index=True)
    portal_featured = Column(Boolean, default=False)
    author_name = Column(String(255), nullable=True)
    created_at = Column(DateTime, server_default=func.now(), index=True)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    # Relationships
    user = relationship("User", backref="knowledge_items")
    conversation = relationship("Conversation", backref="knowledge_items")

    def __repr__(self):
        return f"<KnowledgeItem(id={self.id}, title={self.title}, content_type={self.content_type})>"
