"""Project model for organizing conversations and tasks."""

from sqlalchemy import Column, String, DateTime, Enum, Integer, Text, JSON, func
from sqlalchemy.orm import relationship
import enum
from app.core.database import Base


class ProjectStatus(str, enum.Enum):
    """Project status levels."""
    ACTIVE = "active"
    COMPLETED = "completed"
    ARCHIVED = "archived"


class Project(Base):
    """
    Project model for organizing related conversations and tasks.

    Projects help users group conversations by topic, goal, or initiative.
    """
    __tablename__ = "projects"

    id = Column(String(36), primary_key=True)  # UUID
    user_id = Column(String(255), nullable=False, index=True)
    name = Column(String(500), nullable=False)
    description = Column(Text, nullable=True)
    status = Column(
        Enum(ProjectStatus),
        default=ProjectStatus.ACTIVE,
        nullable=False,
        index=True
    )
    progress = Column(Integer, default=0, nullable=False)  # 0-100
    tags = Column(JSON, nullable=True)  # ["web-dev", "data-analysis"]
    project_metadata = Column(JSON, nullable=True)  # Additional project metadata
    created_at = Column(DateTime, server_default=func.now(), index=True)
    updated_at = Column(
        DateTime,
        server_default=func.now(),
        onupdate=func.now(),
        index=True
    )

    # Relationships
    # TODO: Enable after adding project_id column to conversations table
    # conversations = relationship(
    #     "Conversation",
    #     back_populates="project",
    #     cascade="all, delete-orphan"
    # )

    def __repr__(self):
        return f"<Project(id={self.id}, name={self.name}, status={self.status})>"

    def to_dict(self):
        """Convert to dictionary for JSON serialization."""
        return {
            "id": self.id,
            "user_id": self.user_id,
            "name": self.name,
            "description": self.description,
            "status": self.status.value,
            "progress": self.progress,
            "tags": self.tags or [],
            "metadata": self.project_metadata or {},
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            # TODO: Enable after adding project_id column
            # "conversation_count": len(self.conversations) if self.conversations else 0,
            "conversation_count": 0,  # Temporary: will be implemented after migration
        }
