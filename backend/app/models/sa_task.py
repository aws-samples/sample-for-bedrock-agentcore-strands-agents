"""SATask model for the personal assistant task management."""

from uuid import uuid4

from sqlalchemy import Column, String, DateTime, Enum, ForeignKey, Text, func
from sqlalchemy.orm import relationship
import enum

from app.core.database import Base


class TaskPriority(str, enum.Enum):
    """Task priority level."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


class SATaskStatus(str, enum.Enum):
    """Task status."""
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class SATask(Base):
    """SA task model for tracking client follow-ups and to-do items."""
    __tablename__ = "sa_tasks"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id = Column(
        String(255),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    description = Column(Text, nullable=False)
    client = Column(String(255), nullable=True, index=True)
    priority = Column(
        Enum(TaskPriority, values_callable=lambda x: [e.value for e in x]),
        default=TaskPriority.MEDIUM,
        index=True
    )
    status = Column(
        Enum(SATaskStatus, values_callable=lambda x: [e.value for e in x]),
        default=SATaskStatus.PENDING,
        index=True
    )
    due_date = Column(DateTime, nullable=True, index=True)
    completed_at = Column(DateTime, nullable=True)
    conversation_id = Column(
        String(36),
        ForeignKey("conversations.id", ondelete="SET NULL"),
        nullable=True
    )
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    # Relationships
    user = relationship("User", backref="sa_tasks")
    conversation = relationship("Conversation", backref="sa_tasks")

    def __repr__(self):
        return f"<SATask(id={self.id}, description={self.description[:50]}, status={self.status})>"
