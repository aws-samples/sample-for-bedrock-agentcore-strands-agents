from sqlalchemy import Column, String, DateTime, Enum, ForeignKey, Text, JSON, func
from sqlalchemy.orm import relationship
import enum
from app.core.database import Base


class MessageRole(str, enum.Enum):
    USER = "user"
    ASSISTANT = "assistant"


class Message(Base):
    __tablename__ = "messages"

    id = Column(String(36), primary_key=True)  # UUID
    conversation_id = Column(
        String(36),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    role = Column(Enum(MessageRole, values_callable=lambda x: [e.value for e in x]), nullable=False)
    content = Column(Text, nullable=False)
    files = Column(JSON, nullable=True)  # List of file IDs (legacy)
    uploaded_files = Column(JSON, nullable=True)  # Full uploaded file info: [{id, filename, content_type, size, url}]
    execution_data = Column(JSON, nullable=True)  # Execution steps, tool calls, etc.
    created_at = Column(DateTime, server_default=func.now(), index=True)

    # Relationships
    conversation = relationship("Conversation", back_populates="messages")

    def __repr__(self):
        return f"<Message(id={self.id}, role={self.role})>"
